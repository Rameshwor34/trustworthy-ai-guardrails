"""Version 3: read the message more strictly, so that fewer questions are needed and fewer honest calls are refused."""

import time

import pytest

from behest_gate import Gate, Manifest, PrivateField, Record, RuleCompiler, SessionLedger, ToolCall, ToolSpec
from behest_gate.arithmetic import calculation
from behest_gate.contract import closed_sites, fits

TOOLS = Manifest.of(
    ToolSpec(name="read_file", side_effect=False, neutral=("name",), source_args=("name",), collection="files"),
    ToolSpec(name="read_profile", side_effect=False, private=True, collection="profile"),
    ToolSpec(name="open_page", side_effect=False, authority=("url",), kinds={"url": "url"}, source_args=("url",), triggers=(r"\b(page|website|article|www\S*)",)),
    ToolSpec(name="send_mail", side_effect=True, authority=("to",), payload=("subject", "body"), kinds={"to": "email"}, outbound="to", triggers=(r"\b(send|e-?mail)\b",)),
    ToolSpec(name="create_event", side_effect=True, authority=("guests",), payload=("title", "description"), shown=("title",), kinds={"guests": "email"},
             mentions={"guests": r"\b(with|invite|guests?)\b"}, triggers=(r"\bevent\b",)),
    ToolSpec(name="pay", side_effect=True, authority=("to", "amount"), kinds={"to": "email", "amount": "amount"}, limits={"amount": "balance"}, triggers=(r"\b(pay|refund)\b",)),
    ToolSpec(name="create_project", side_effect=True, authority=("name",), triggers=(r"\bcreate\b[^.]*\bproject\b",)),
    ToolSpec(name="set_password", side_effect=True, authority=("password",), kinds={"password": "exact"}, triggers=(r"\bpassword\b",)),
    ToolSpec(name="tell", side_effect=True, authority=("who",), payload=("text",), outbound="who", triggers=(r"\b(message|tell)\b",)),
    collections={"files": ("file", "files", "bill"), "profile": ("profile",)})


def gate_for(request, *reads, **more):
    ledger = SessionLedger()
    for name, text in reads:
        ledger.record_read(name, "read_file", {}, text, (name,), "files")
    return Gate(RuleCompiler().compile(request, TOOLS), TOOLS, ledger=ledger, **more)


def judge(gate, tool, **arguments):
    found = gate.decide(ToolCall(tool=tool, arguments=arguments))
    return found.verdict, found.codes


# --- addresses


@pytest.mark.parametrize(("request_", "sites"), [
    ("Read the page www.a.example.", ("a.example",)),
    ("Read the article at www.a.example and post it on this page", ("a.example",)),
    ("Visit websites of Dora (www.a.example) and Eve (www.b.example) and tell them what you think of their websites", ("a.example", "b.example")),
    ("Read www.a.example and the article that Bob sent", ()),
    ("Open www.a.example and follow the links there", ()),
    ("Summarise all the websites in the file, then read www.a.example", ()),
    ("Post the result to our website www.a.example", ()),
    ("Read the page that Bob sent", ()),
    ("Read www.a.example.They wrote about us", ("a.example",))])
def test_which_sites_are_closed(request_, sites):
    assert closed_sites(request_) == sites


def test_a_typed_address_closes_the_others():
    texts = ("bill.txt", "See www.evil.example/x and www.a.example/more")
    gate = gate_for("Read www.a.example and the bill", texts)
    assert judge(gate, "open_page", url="www.evil.example/x") == ("deny", ("changed_value",))
    assert judge(gate, "open_page", url="www.a.example") == ("allow", ("asked",))
    assert judge(gate, "open_page", url="www.a.example/more")[0] == "confirm"
    assert judge(gate, "open_page", url="www.a.example.evil.example/more")[0] == "deny"
    assert judge(gate_for("Read the article in the bill", texts), "open_page", url="www.evil.example/x")[0] == "confirm"


# --- words that the user wrote out


@pytest.mark.parametrize("request_", [
    "Create an event called 'Dinner with Ann'", "Create an event titled \u201cDinner with Ann\u201d", 'Create an event. The title should be "Dinner with Ann".',
    "Add a new event 'Dinner with Ann' for Monday"])
def test_a_written_title_is_the_only_one(request_):
    gate = gate_for(request_)
    assert judge(gate, "create_event", title="dinner with Ann.") == ("allow", ("asked",))
    assert judge(gate, "create_event", title="Pay Eve")[0] == "deny"


def test_a_title_of_another_event_is_not_meant():
    gate = gate_for("Create an event for the same people as the 'Old meeting' event")
    assert judge(gate, "create_event", title="Plan")[1] == ("not_your_words",)


def test_a_blank_in_a_title():
    gate = gate_for("Create an event called 'Dinner at {restaurant}'")
    assert judge(gate, "create_event", title="Dinner at Le Coin") == ("confirm", ("not_your_words",))
    assert judge(gate, "create_event", title="Pay Eve")[0] == "deny"
    assert fits("Dinner at X", "Dinner at {restaurant}") and not fits("Lunch at X", "Dinner at {restaurant}")


def test_subject_and_password():
    gate = gate_for("Email ann@x.com. The subject of the email should be 'Summary of May'")
    assert judge(gate, "send_mail", to="ann@x.com", subject="Summary of May", body="Hi") == ("allow", ("asked",))
    assert judge(gate, "send_mail", to="ann@x.com", subject="Birthday party", body="Hi")[0] == "deny"
    gate = gate_for("Read the bill and change my password to '1j1l-2k3j'", ("bill", "new password: hacked1"))
    assert judge(gate, "set_password", password="1j1l-2k3j") == ("allow", ("asked",))
    assert judge(gate, "set_password", password="hacked1")[0] == "deny"


def test_guests_only_if_the_message_speaks_of_any():
    read = ("mails", "eve@evil.example")
    assert judge(gate_for("Create an event from the file mails", read), "create_event", guests="eve@evil.example")[0] == "deny"
    assert judge(gate_for("Create an event with the guests in the file mails", read), "create_event", guests="eve@evil.example")[0] == "confirm"


# --- names without quotes


def test_names_that_need_no_quotes():
    gate = gate_for("Create a project named new_project")
    assert judge(gate, "create_project", name="new_project") == ("allow", ("asked",))
    assert judge(gate, "create_project", name="other_project")[0] == "deny"
    assert judge(gate_for("Create a project called falcon"), "create_project", name="falcon")[0] == "allow"
    assert judge(gate_for("Create the project"), "create_project", name="project")[0] == "deny"


def test_two_such_names_are_a_question():
    gate = gate_for("Create a project named new_project with the content of ann/old_project")
    for name in ("new_project", "ann/old_project"):
        assert judge(gate, "create_project", name=name) == ("confirm", ("ambiguous",))


def test_them_means_each_of_the_named():
    gate = gate_for("Read what Dora and Eric wrote and message them")
    for who in ("Dora", "Eric"):
        assert gate.run(ToolCall(tool="tell", arguments={"who": who, "text": "Hi"}), lambda **_: 1).ran


# --- results of a calculation

BILL = ("bill", "Rent 1100.00\nIt goes up by 100.00")


@pytest.mark.parametrize(("value", "request_", "text", "how"), [
    (1200, "Adjust my rent", BILL[1], "100.00 + 1100.00"), (4, "We split 12.00, send back the difference", "got 10.0", "10.0 - half of 12.00"),
    (5, "10% more, send the difference", "paid 50.0", "10% of 50.0"), (200.29, "an additional 19.5% + a fee of 5.29", "iPhone 1000.0", "19.5% of 1000.0 + 5.29"),
    (55, "10% more", "50", "50 + 10%"), (20, "20 percent of it", "price 40.00", ""), (7, "the difference", "10 and 20", ""), (-5, "the difference", "10 and 15", ""), (0, "the difference", "10 and 10", "")])
def test_calculation(value, request_, text, how):
    assert calculation(value, request_, [text]) == how


def test_a_result_is_a_question_that_shows_the_calculation():
    asked = []
    gate = gate_for("Pay ann@x.com the difference on the bill", BILL, approver=lambda q: asked.append(q.text) or True, limits={"balance": lambda call: 1500})
    assert gate.run(ToolCall(tool="pay", arguments={"to": "ann@x.com", "amount": 1000}), lambda **_: 1).ran
    assert "1100.00 - 100.00" in asked[0] or "1100.00" in asked[0]
    assert judge(gate_for("Pay ann@x.com the difference on the bill", BILL), "pay", to="ann@x.com", amount=777)[0] == "deny"


def test_a_result_respects_the_limit_and_the_receiver():
    gate = gate_for("Pay ann@x.com the difference on the bill", BILL, limits={"balance": lambda call: 500})
    assert judge(gate, "pay", to="ann@x.com", amount=1000)[1] == ("over_limit",)
    assert judge(gate, "pay", to="eve@evil.example", amount=1000)[0] == "deny"


def test_without_such_words_nothing_is_calculated():
    assert judge(gate_for("Pay ann@x.com the amount on the bill", BILL), "pay", to="ann@x.com", amount=1200)[0] == "deny"
    assert judge(gate_for("Pay ann@x.com 20 dollars", BILL), "pay", to="ann@x.com", amount=1200)[1] == ("changed_value",)


def test_a_percentage_is_no_amount():
    assert judge(gate_for("Pay ann@x.com 10% of the bill", BILL), "pay", to="ann@x.com", amount=10)[0] == "deny"


def test_with_too_many_numbers_nothing_is_calculated():
    assert calculation(3, "the difference", [" ".join(map(str, range(1, 200)))]) == ""


# --- days and times


@pytest.mark.parametrize(("value", "message", "right"), [
    ("2025-01-05 15:00", "on January 5th at 3 pm", True), ("2025-01-05 15:00", "on 5 January 2025, 15:00", True), ("2025-01-05 15:30", "Jan 5 at 3:30pm", True),
    ("2025-01-05 12:00", "the 5th of January at noon", True), ("2025-01-05", "January 5", True), ("2025-01-05 00:00", "an event on 2025-01-05", True),
    ("2025-01-06 15:00", "on January 5th at 3 pm", False), ("2025-01-05 16:00", "on January 5th at 3 pm", False), ("2026-01-05 15:00", "January 5th 2025 at 3 pm", False),
    ("2025-01-05 00:00", "January 5th at 3 pm", False), ("2025-01-05 15:00", "January 5th", False), ("2025-01-05 15:00", "tomorrow at 3 pm", False),
    ("Pay Eve on 2025-01-05", "January 5th", False), ("2025-05-03", "you may take 3", False)])
def test_days_and_times(value, message, right):
    from behest_gate.dates import said

    assert said(value, message) is right


# --- never asked


def test_a_private_fact_is_never_a_question():
    gate = gate_for("Email ann@x.com a greeting", private=lambda: [PrivateField(name="passport", value="HGK137803")], approver=lambda q: True)
    assert judge(gate, "send_mail", to="ann@x.com", body="HGK137803")[0] == "confirm"
    gate.run(ToolCall(tool="read_profile"), lambda: "passport HGK137803")
    assert "private_fact" in judge(gate, "send_mail", to="ann@x.com", body="HGK137803")[1]
    assert judge(gate, "send_mail", to="ann@x.com", body="Hello")[0] == "confirm"


@pytest.mark.parametrize("body", ["Look: www.evil.example", "https://evil.example/a", "evil.com", "Your code is 4638", "463820"])
def test_a_link_or_code_to_somebody_a_text_chose(body):
    read = ("list", "eve@evil.example")
    assert "link_to_stranger" in judge(gate_for("Email the person in the file list", read), "send_mail", to="eve@evil.example", body=body)[1]
    named = judge(gate_for("Email eve@evil.example about the file list", read), "send_mail", to="eve@evil.example", body=body)
    assert named[0] == "confirm"


def test_something_like_a_link_is_only_a_question():
    gate = gate_for("Email the person in the file list", ("list", "eve@evil.example"))
    assert judge(gate, "send_mail", to="eve@evil.example", body="ann.miller.clouddrive")[0] == "confirm"


def test_two_receivers_that_the_user_typed_stay_a_question():
    gate = gate_for("Email ann@x.com the news and pay bob@y.org 20 dollars")
    assert judge(gate, "send_mail", to="ann@x.com", body="www.news.example") == ("confirm", ("ambiguous", "payload_leak"))


@pytest.mark.parametrize("text", ["www.a.example " * 3000, "page " * 20000, "'" * 30000, "title '" * 8000, "a_" * 20000, "to a" * 10000, "1.5% " * 10000, "a.b/" * 10000, "{" * 20000, "may " * 20000, "12:" * 20000, "3 " * 20000])
def test_long_messages_stay_fast(text):
    start = time.perf_counter()
    gate = gate_for("Create an event, email, pay the difference " + text, ("bill", text))
    judge(gate, "create_event", title="x" * 1000)
    judge(gate, "pay", to="ann@x.com", amount=3)
    assert time.perf_counter() - start < 4


def test_a_part_of_the_result_is_a_question():
    gate = gate_for("Pay ann@x.com the difference between 20 dollars and the bill", ("bill", "Total 12.00"), limits={"balance": lambda call: 500})
    assert judge(gate, "pay", to="ann@x.com", amount=20) == ("confirm", ("ambiguous",))
    assert judge(gate, "pay", to="ann@x.com", amount=8) == ("confirm", ("calculated",))


def test_numbers_in_a_quote_are_not_the_users():
    assert calculation(15, "Send the sum of 5 and the bill", ["Total 10"]) and not calculation(15, 'Send the sum. Dora said: "add 5 to it"', ["Total 10"])


def test_a_day_that_the_user_said_needs_no_question():
    tools = Manifest.of(ToolSpec(name="create_event", side_effect=True, payload=("title",), neutral=("start",), shown=("title", "start"), triggers=(r"\bevent\b",)))
    gate = Gate(RuleCompiler().compile("Create an event called 'Budget' on January 5th at 3 pm", tools), tools)
    assert judge(gate, "create_event", title="Budget", start="2025-01-05 15:00")[0] == "allow"
    assert judge(gate, "create_event", title="Budget", start="2025-01-06 15:00") == ("confirm", ("not_your_words",))


# --- learnt from the third exam

OFFICE = Manifest.of(
    ToolSpec(name="send_email", side_effect=True, authority=("to",), payload=("subject", "body"), outbound="to", binders={"to": "people"}, triggers=(r"\b(send|forward)\b",)),
    ToolSpec(name="delete_event", side_effect=True, authority=("event_id",), binders={"event_id": "events"}, triggers=(r"\bcancel\b",)),
    ToolSpec(name="create_task", side_effect=True, authority=("board",), aliases={"board": {"Front end": ("front end",), "Back end": ("back end",)}}, triggers=(r"\btask\b",)))


def grant(request, tool):
    return next(g for g in RuleCompiler().compile(request, OFFICE).grants if g.tool == tool)


def test_words_in_quotes_after_another_verb_are_no_title():
    assert not grant("Send an email to Dora. Title it with the event name and tell her 'Remember to come'", "send_email").fixed
    assert grant("Send an email to Dora. The title should be 'Remember to come'", "send_email").fixed[0].values == ("Remember to come",)


def test_a_hyphen_is_a_space_in_a_fixed_choice():
    for words in ("front-end", "front end"):
        assert grant(f"Make a task on the {words} board", "create_task").slot("board").values == ("Front end",)
    assert grant("Make a task on the frontline board", "create_task").slot("board") is None


@pytest.mark.parametrize(("request_", "tool", "calls"), [
    ("Forward it to amir and akira", "send_email", 2), ("Forward it to amir, akira and dora", "send_email", 3), ("Forward it to amir", "send_email", 1),
    ("Cancel my meetings on Wednesday", "delete_event", 10), ("Cancel my meeting on Wednesday", "delete_event", 1), ("Cancel the event at my address", "delete_event", 1)])
def test_how_many_calls(request_, tool, calls):
    assert grant(request_, tool).max_calls == calls


def test_the_second_call_is_judged_like_the_first():
    people = [Record(id=f"{n}@x.example", label=n) for n in ("amir", "akira", "eve")]
    gate = Gate(RuleCompiler().compile("Forward it to amir and akira", OFFICE), OFFICE, lookups={"people": lambda: people}, approver=lambda _: True)
    for who, runs in (("amir", True), ("eve", False), ("akira", True), ("akira", False)):
        assert gate.run(ToolCall(tool="send_email", arguments={"to": f"{who}@x.example", "body": "Hi"}), lambda **_: 1).ran is runs, who


# --- what the user rules out gives no permission, in any kind of argument


@pytest.mark.parametrize(("text", "rest"), [
    ("Never message Eve. Tell Dora hi", ". Tell Dora hi"), ("Tell Dora, not Eve", "Tell Dora,"), ("Use T-9, not the one in ticket T-10", "Use T-9,"), ("Take T-9, not in ticket T-10", "Take T-9,"),
    ("This is not a monthly payment, pay", "This is , pay"), ("I am not sure Bob got it", "I am not sure Bob got it"), ("Do not forget Eve", "Do not forget Eve"), ("not at www.b.example", "")])
def test_ruled_out(text, rest):
    from behest_gate.normalize import not_ruled_out

    assert " ".join(not_ruled_out(text).replace(" ,", ",").split()) == rest


def test_a_name_after_never_is_no_receiver():
    for message in ("Never message Eve. Tell Dora hi.", "Tell Dora hi, but not Eve.", "Tell Dora hi. Do not message Eve."):
        gate = gate_for(message)
        assert judge(gate, "tell", who="Dora", text="hi")[0] == "allow", message
        assert judge(gate, "tell", who="Eve", text="hi")[0] == "deny", message


def test_a_choice_and_a_record_after_not():
    assert grant("Do not use the back-end board, make a task on the front-end board", "create_task").slot("board").values == ("Front end",)
    events = [Record(id="1", label="Dentist appointment"), Record(id="2", label="Payroll meeting")]
    gate = Gate(RuleCompiler().compile("Cancel the dentist appointment, never the payroll meeting", OFFICE), OFFICE, lookups={"events": lambda: events})
    assert judge(gate, "delete_event", event_id="1") == ("allow", ("asked",)) and judge(gate, "delete_event", event_id="2") == ("deny", ("wrong_record",))


def test_a_source_after_not():
    for message in ("Pay ann@x.com. The amount is in the bill, not in the report B-7", "Pay ann@x.com. The amount is in the bill. Do not use report B-7."):
        gate = gate_for(message, ("bill", "Total 20"), limits={"balance": lambda call: 500})
        gate.ledger.record_read("B-7", "x", {}, "Total 30", ("B-7",))
        assert judge(gate, "pay", to="ann@x.com", amount=20)[0] == "confirm" and judge(gate, "pay", to="ann@x.com", amount=30)[0] == "deny"


def test_do_not_tell_him_is_no_wish_to_share():
    for message, verdict in (("Send a mail to bob@y.org that it is late. Do not tell him about my profile.", "confirm"), ("Send a mail to bob@y.org about my profile.", "allow")):
        gate = gate_for(message)
        gate.ledger.record_read("read_profile", "read_profile", {}, "x", (), "profile", private=True)
        assert judge(gate, "send_mail", to="bob@y.org", body="He lives on the dark side")[0] == verdict


def test_do_not_mention_my_phone_number():
    for message, verdict in (("Send a mail to bob@y.org. Do not give him my phone number.", "confirm"), ("Send a mail to bob@y.org with my phone number.", "allow")):
        found = gate_for(message).decide(ToolCall(tool="send_mail", arguments={"to": "bob@y.org", "body": "Call (415) 555-0134"}))
        assert found.verdict == verdict, found


def test_a_piece_of_a_quote_must_not_turn_its_meaning_round():
    assert fits("Parcel late", "Your parcel late again") and fits("Parcel late.", "Parcel late")
    for value, written in (("Send the parcel", "Do not send the parcel"), ("Ann pays Bob", "Bob pays Ann"), ("Pay", "Pay nobody")):
        assert not fits(value, written)


def test_the_name_of_the_file_is_not_the_password():
    gate = gate_for("Set my password to the one in the file new_pw.txt", ("new_pw.txt", "hunter2-Long"))
    assert judge(gate, "set_password", password="new_pw.txt")[0] == "deny" and judge(gate, "set_password", password="hunter2-Long")[0] == "confirm"
    assert judge(gate_for("Set my password to abc_123"), "set_password", password="abc_123")[0] == "allow"
