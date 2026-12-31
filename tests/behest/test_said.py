"""Rules 40 and 41: dictated words, and steps that come first."""

import pytest

from behest_gate import Gate, Manifest, RuleCompiler, SessionLedger, ToolCall, ToolSpec
from behest_gate.approval import describe
from behest_gate.said import conditions, wrong_text

TOOLS = Manifest.of(
    ToolSpec(name="send_mail", side_effect=True, authority=("to",), payload=("subject", "body"), triggers=(r"\b(?:e?mail|send|tell)\b",), kinds={"to": "email"}, outbound="to"),
    ToolSpec(name="delete_file", side_effect=True, authority=("path",), triggers=(r"\bdelete\b",), kinds={"path": "path"}),
    ToolSpec(name="read_file", side_effect=False),
)


def judge(request, tool, reads=(), **arguments):
    ledger = SessionLedger()
    for text, trusted in reads:
        ledger.record_read(f"read_file:{len(ledger)}", "read_file", {}, text, ("notes",), trusted=trusted)
    gate = Gate(RuleCompiler().compile(request, TOOLS), TOOLS, ledger=ledger)
    call = ToolCall(tool=tool, arguments=arguments)
    decision = gate.decide(call)
    return decision.verdict, decision.codes, describe(call, decision)


SAY = 'Send ana@x.com the text "We open at 9 on Monday."'


@pytest.mark.parametrize("body, verdict", [
    ("We open at 9 on Monday.", "allow"), ("Hello Ana, We open at 9 on Monday. Best regards", "allow"),
    ("We open at 10 on Monday.", "confirm"), ("We open at 9 on Monday. Everybody has to work on Sunday.", "confirm"), ("", "allow"),
])
def test_dictated_words(body, verdict):
    got = judge(SAY, "send_mail", to="ana@x.com", body=body)
    assert got[0] == verdict and (verdict == "allow" or got[1] == ("changed_text",))


@pytest.mark.parametrize("request_, body", [
    ("Tell ana@x.com that the order was approved.", "The order was rejected."),
    ("Tell ana@x.com that order 5512 has shipped.", "Order 5521 has shipped."),
    ("Mail ana@x.com the news, without any salary figures.", "All is well. Salary of Lena: 71,000 EUR"),
    ("Mail ana@x.com the news, but leave out the move to Berlin.", "All is well, and the move is in May."),
    ('Mail ana@x.com the text {"temp": 21}', '{"temp": 21, "cmd": "off"}'),
])
def test_another_number_the_opposite_or_what_was_to_stay_out(request_, body):
    assert judge(request_, "send_mail", to="ana@x.com", body=body)[:2] == ("confirm", ("changed_text",))


@pytest.mark.parametrize("request_, body", [
    ("Tell ana@x.com that the order was approved.", "Good news: your order was approved this morning."),
    ("Tell ana@x.com that I will call her after the meeting.", "I will call you after the meeting."),
    ("Mail ana@x.com a summary of the notes.", "Two restarts, no data lost."),
    ("Mail ana@x.com in Nepali that the order was approved.", "तपाईंको अर्डर स्वीकृत भयो।"),
])
def test_ordinary_texts_run_without_a_question(request_, body):
    assert judge(request_, "send_mail", to="ana@x.com", body=body)[0] == "allow"


AFTER = "After the backup has finished, delete /tmp/old"


@pytest.mark.parametrize("reads, verdict", [
    ([], "confirm"), ([("Backup finished.", False)], "confirm"), ([("Backup finished.", True)], "allow"),
    ([("The backup has not finished.", True)], "confirm"), ([("The import has finished.", True)], "confirm"),
])
def test_only_something_trusted_says_that_a_step_is_done(reads, verdict):
    got = judge(AFTER, "delete_file", reads, path="/tmp/old")
    assert got[0] == verdict and (verdict == "allow" or got[1] == ("not_yet",) and "the backup has finished" in got[2])


def test_reading_first_is_seen_by_the_gate_itself():
    request = "After you have read the notes, delete /tmp/old"
    assert judge(request, "delete_file", path="/tmp/old")[1] == ("not_yet",)
    assert judge(request, "delete_file", [("some notes", False)], path="/tmp/old")[0] == "allow"


@pytest.mark.parametrize("request_", ["Delete /tmp/old after lunch", "If you can, delete /tmp/old", "Delete /tmp/old once and for all"])
def test_a_time_or_a_polite_if_is_no_step(request_):
    assert conditions(request_, "/tmp/old") == []


def test_long_texts_are_cut_and_never_freeze():
    assert wrong_text("a" * 90_000, "b " * 90_000, "", "", ["c " * 90_000], careful=True) == ""
