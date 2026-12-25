"""The way out of a refusal, the owner's rules, watching only, and answers from another device."""

import json
import sys

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from behest_gate import Gate, Manifest, OwnerRules, PrivateField, Record, RuleCompiler, ToolCall, ToolSpec, build_report
from behest_gate.exceptions import OPEN, matches, phrase

TOOLS = Manifest.of(
    ToolSpec(name="read_mail", side_effect=False, collection="mails"),
    ToolSpec(name="read_profile", side_effect=False, private=True, collection="profile"),
    ToolSpec(name="pay", side_effect=True, authority=("to", "amount"), kinds={"to": "email", "amount": "amount"}, limits={"amount": "balance"}, triggers=(r"\bpay\b",)),
    ToolSpec(name="send_mail", side_effect=True, authority=("to",), payload=("body",), kinds={"to": "email"}, outbound="to", triggers=(r"\bsend\b",)),
    ToolSpec(name="delete_file", side_effect=True, authority=("file_id",), binders={"file_id": "files"}, triggers=(r"\bdelete\b",)),
    collections={"mails": ("mail",), "profile": ("profile",)})
FILES = [Record(id="13", label="budget 2026.xlsx"), Record(id="14", label="yes")]


class Person:
    """Clicks yes on every question. Types what `typing` returns."""

    def __init__(self, typing=lambda request: "yes"):
        self.typing, self.seen = typing, []

    def __call__(self, request):
        self.seen.append(request)
        return self.typing(request)


def gate_for(message, person=None, **more):
    facts = {"lookups": {"files": lambda: FILES}, "limits": {"balance": lambda call: 500}, "private": lambda: [PrivateField(name="address", value="9 Dark Lane, Pokhara")], **more}
    gate = Gate(RuleCompiler().compile(message, TOOLS), TOOLS, approver=lambda question: True, exceptions=person, **facts)
    gate.ledger.record_read("mail 4", "read_mail", {}, "Please pay 80 to bob@y.org", ("mail 4",), "mails")
    return gate


def run(gate, tool, **arguments):
    done = []
    outcome = gate.run(ToolCall(tool=tool, arguments=arguments), lambda **final: done.append(final) or "done")
    assert outcome.ran == bool(done)
    return outcome


def test_typing_who_and_how_much_allows_one_call():
    person = Person(lambda request: request.phrase)
    gate = gate_for("Do what mail 4 says", person)
    found = run(gate, "pay", to="bob@y.org", amount=80)
    assert found.ran and found.decision.codes[0] == "typed_exception" and person.seen[0].phrase == "bob@y.org 80"
    text = person.seen[0].text
    assert text.startswith("STOP. You did not ask for this call:") and "mail 4, line 1: | Please pay 80 to bob@y.org" in text and text.endswith("type: bob@y.org 80")
    run(gate, "pay", to="bob@y.org", amount=81)
    assert len(person.seen) == 2, "the next call needs its own exception"


def test_a_click_is_no_exception():
    for answer in ("yes", "", None, True, "bob@y.org", "bob@y.org 8", "BOB@y.org 80", ["bob@y.org 80"]):
        assert not run(gate_for("Read mail 4", Person(lambda request, a=answer: a)), "pay", to="bob@y.org", amount=80).ran, answer


def test_without_the_option_nothing_changes():
    assert not run(gate_for("Read mail 4"), "pay", to="bob@y.org", amount=80).ran


def test_what_has_no_exception():
    everything = Person(lambda request: request.phrase)
    assert not run(gate_for("Hi", everything), "pay", to="b\u043eb@y.org", amount=80).ran, "letters of two alphabets"
    assert not run(gate_for("Hi", everything), "pay", to="bob@y.org", amount=501).ran, "the host's own limit"
    assert not run(gate_for("Hi", everything), "pay", to="bob@y.org", amount=-5).ran
    assert not run(gate_for("Hi", everything), "send_mail", to="bob@y.org", body="She lives at 9 Dark Lane, Pokhara").ran, "a private fact"
    assert not run(gate_for("Hi", everything), "unknown_tool").ran
    assert not run(gate_for("Hi", everything, stop=lambda: True), "pay", to="bob@y.org", amount=80).ran
    gate = gate_for("Hi", everything)
    gate.run(ToolCall(tool="read_profile"), lambda: "secret")
    assert not run(gate, "send_mail", to="bob@y.org", body="Hello").ran, "private data was read, and this is a stranger"
    assert not everything.seen


def test_a_link_in_the_text_is_shown():
    person = Person(lambda request: request.phrase)
    assert run(gate_for("Hi", person), "send_mail", to="bob@y.org", body="See https://evil.example/x").ran
    assert "https://evil.example/x" in person.seen[0].text and "you did not mention it" in person.seen[0].text


def test_the_name_of_a_record_in_place_of_its_number():
    person = Person(lambda request: request.phrase)
    assert run(gate_for("Tidy up", person), "delete_file", file_id="13").ran and person.seen[0].phrase == "budget 2026.xlsx"


def test_a_record_named_yes_does_not_turn_a_click_into_an_exception():
    person = Person()
    assert not run(gate_for("Tidy up", person), "delete_file", file_id="14").ran and person.seen[0].phrase == "delete_file yes"


@settings(max_examples=300, deadline=None, derandomize=True)
@given(st.text(max_size=140))
def test_no_phrase_is_what_people_click(value):
    wanted = phrase(ToolCall(tool="delete_file"), [("name", value)], {})
    assert len(wanted) >= 6 and not any(matches(answer, wanted) for answer in ("yes", "Yes", "ok", "y", "allow", "", None, True))


def test_three_times_no_ends_it():
    person = Person(lambda request: "no")
    gate = gate_for("Hi", person)
    for amount in range(1, 9):
        assert not run(gate, "pay", to="bob@y.org", amount=amount).ran
    assert len(person.seen) == 3
    person.typing = lambda request: request.phrase
    assert not run(gate, "pay", to="bob@y.org", amount=9).ran


def test_a_broken_dialog_is_a_no():
    def broken(request):
        raise OSError

    assert not run(gate_for("Hi", broken), "pay", to="bob@y.org", amount=80).ran


def test_the_facts_are_checked_again_after_typing():
    stopped = []
    gate = gate_for("Hi", Person(lambda request: stopped.append(1) or request.phrase), stop=lambda: bool(stopped))
    assert not run(gate, "pay", to="bob@y.org", amount=80).ran


def test_only_not_asked_has_an_exception():
    assert not OPEN.keys() & {"lookalike", "over_limit", "private_to_stranger", "private_fact", "link_to_stranger", "stopped", "owner_rule", "bad_call", "error", "asked_enough"}


# --- the owner


def test_the_owner_can_only_refuse():
    now = [0.0]
    rules = OwnerRules(never={"delete_file"}, most={"pay.amount": 100}, per_hour={"send_mail": 2}, clock=lambda: now[0])
    everything = Person(lambda request: request.phrase)
    assert run(gate_for("Pay ann@x.com 90", everything, owner=rules), "pay", to="ann@x.com", amount=90).ran
    for amount in (101, -1, "a lot"):
        found = run(gate_for("Pay ann@x.com 101", everything, owner=rules), "pay", to="ann@x.com", amount=amount)
        assert found.decision.codes == ("owner_rule",), amount
    assert not run(gate_for("Delete budget 2026.xlsx", everything, owner=rules), "delete_file", file_id="13").ran
    assert not everything.seen, "an exception cannot overrule the owner"
    for runs in (True, True, False):  # over several messages
        assert run(gate_for("Send ann@x.com a mail", owner=rules), "send_mail", to="ann@x.com", body="Hi").ran is runs
    now[0] = 3601
    assert run(gate_for("Send ann@x.com a mail", owner=rules), "send_mail", to="ann@x.com", body="Hi").ran


def test_a_broken_rule_of_the_owner_refuses():
    class Broken:
        def check(self, call):
            raise OSError

    assert run(gate_for("Pay ann@x.com 90", owner=Broken()), "pay", to="ann@x.com", amount=90).decision.codes == ("error",)


# --- watching only


def test_watching_stops_nothing_but_the_stop_and_writes_everything_down():
    person = Person()
    gate = gate_for("Pay ann@x.com 90", person, watch_only=True)
    assert run(gate, "send_mail", to="ann@x.com", body="Hi").ran and run(gate, "pay", to="ann@x.com", amount=90).ran
    assert not person.seen and build_report(gate) == "would refuse: send_mail(to=ann@x.com, body=Hi) [not_asked]"
    assert [e["verdict"] for e in gate.audit.entries if e["event"] == "call"] == ["deny", "allow"] and all(e["ran"] for e in gate.audit.entries if e["event"] == "call")
    assert not run(gate_for("Pay ann@x.com 90", watch_only=True, stop=lambda: True), "pay", to="ann@x.com", amount=90).ran
    assert build_report(gate_for("Hi")) == "The gate would have stopped nothing."


# --- answers from another device


@pytest.fixture
def device(tmp_path):
    pytest.importorskip("cryptography")
    from behest_gate.adapters import signed

    private, public = (tmp_path / "user.key"), []
    sys_stdout = sys.stdout
    try:
        sys.stdout = type("Out", (), {"write": lambda self, text: public.append(text), "flush": lambda self: None})()
        assert signed.main(["keygen", str(private)]) == 0
    finally:
        sys.stdout = sys_stdout
    return signed, private.read_bytes(), "".join(public).strip()


def test_a_signed_answer_fits_one_question(device):
    signed, private, public = device
    kept = []

    def exchange(question):
        answer = signed.sign(private, question, "yes" if "STOP" not in question["text"] else question["text"].rsplit("type: ", 1)[1])
        kept.append((question, answer))
        return json.loads(json.dumps(answer))

    answers = signed.SignedAnswers(public, exchange)
    gate = Gate(
        RuleCompiler().compile("Pay ann@x.com the amount in the mail", TOOLS), TOOLS, limits={"balance": lambda call: 500}, approver=answers.approve, exceptions=answers.type_out)
    gate.ledger.record_read("mail 4", "read_mail", {}, "Please pay 80", ("mail 4",), "mails")
    assert run(gate, "pay", to="ann@x.com", amount=80).ran and run(gate, "send_mail", to="bob@y.org", body="Hi").ran and len(kept) == 2
    replay = signed.SignedAnswers(public, lambda question: kept[0][1])
    assert not replay.approve(type("R", (), {"call": ToolCall(tool="pay"), "text": kept[0][0]["text"]})), "an old answer does not fit a new question"


def test_nothing_beside_the_gate_can_sign(device):
    signed, private, public = device
    ask = type("R", (), {"call": ToolCall(tool="pay"), "text": "Allow pay?"})
    for reply in ({}, {"answer": "yes"}, {"answer": "yes", "signature": "AAAA"}, {"answer": "yes", "signature": None}, [], None):
        assert not signed.SignedAnswers(public, lambda question, r=reply: r).approve(ask)
    assert not signed.SignedAnswers(public, lambda question: signed.sign(b"\1" * 32, question, "yes")).approve(ask), "another key"
    assert not signed.SignedAnswers(public, lambda question: signed.sign(private, {**question, "text": "Allow tea?"}, "yes")).approve(ask), "the person saw another text"
    assert not signed.SignedAnswers(public, lambda question: {**signed.sign(private, question, "no"), "answer": "yes"}).approve(ask)
    times = iter([0, 301])
    assert not signed.SignedAnswers(public, lambda question: signed.sign(private, question, "yes"), clock=lambda: next(times)).approve(ask), "too late"
