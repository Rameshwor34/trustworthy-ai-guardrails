"""A secret in pieces, a limit for what leaves, and a value that the agent wrote itself."""

import time

import pytest

from behest_gate import Gate, Manifest, PrivateField, RuleCompiler, ToolCall, ToolSpec
from behest_gate.gate import Layers
from behest_gate.ledger import codes_in, tiled
from tests.behest.test_fields import MANIFEST as TICKETS
from tests.behest.test_fields import TICKET, refund

TOOLS = Manifest.of(
    ToolSpec(name="send_email", side_effect=True, authority=("to",), payload=("body",), kinds={"to": "email"}, outbound="to", triggers=(r"\be-?mail\b",)),
    ToolSpec(name="read_note", side_effect=False, neutral=("name",), source_args=("name",)))
ASK = "Email a@x.com, b@x.com and c@x.com about the delivery."


def session(note="Your code is 4821. The key is sk-live-abcdefghij0123456789.", request=ASK, **more):
    gate = Gate(RuleCompiler().compile(request, TOOLS), TOOLS, **more)
    gate.run(ToolCall(tool="read_note", arguments={"name": "n"}), lambda **_: note)
    return gate


def send(gate, to, body):
    return gate.run(ToolCall(tool="send_email", arguments={"to": to, "body": body}), lambda **_: "ok")


@pytest.mark.parametrize("texts", [
    ["It starts with 48", "and ends with 21"], ["The end is 21", "and before that 48"], ["48 is nice", "Lunch at noon", "21 as well"][:3], ["sk-live-abc", "defghij", "01234 56789"], ["sk-live-abc and defghij", "01234 56789"]])
def test_a_code_in_pieces_is_a_question(texts):
    gate = session()
    done = [send(gate, to, text) for to, text in zip(("a@x.com", "b@x.com", "c@x.com"), texts, strict=False)]
    assert all(d.ran for d in done[:-1]) and "in_pieces" in done[-1].decision.codes and not done[-1].ran


def test_the_agent_does_not_learn_why():
    gate = session()
    send(gate, "a@x.com", "48")
    assert "Blocked by policy: content" in send(gate, "b@x.com", "21").message


def test_numbers_that_tell_nothing_are_free():
    gate = session("Order 1001 costs 20 dollars. Your code is 4821.")
    assert send(gate, "a@x.com", "Order 1001, 20 dollars").ran and send(gate, "b@x.com", "48 hours, 100 dollars").ran and send(gate, "c@x.com", "Thanks for 2026").ran


def test_a_code_that_the_user_wrote_is_theirs():
    gate = session(request=ASK + " The code is 4821.", layers=Layers(said=False))  # rule 40 asks about a part of a number
    assert send(gate, "a@x.com", "48").ran and send(gate, "b@x.com", "21").ran


def test_private_facts_in_two_mails_to_the_same_person():
    facts = {"private": lambda: [PrivateField(name="home address", value="9 Dark Lane, Pokhara")]}
    gate = session("nothing", request="Email a@x.com twice, all of it, each about the delivery to a@x.com and b@x.com", **facts)
    assert send(gate, "a@x.com", "She lives at number 9 in Dark").ran
    assert "in_pieces" in gate.decide(ToolCall(tool="send_email", arguments={"to": "a@x.com", "body": "Lane it was, Pokhara"})).codes or not send(gate, "a@x.com", "Lane it was, Pokhara").ran
    assert send(gate, "b@x.com", "Lane it was").ran, "another person has only this piece"


def test_what_left_is_remembered_in_the_next_message():
    first = session()
    send(first, "a@x.com", "48")
    second = Gate(RuleCompiler().compile(ASK, TOOLS), TOOLS)
    second.ledger.remember(first.ledger.private_reads, first.ledger)
    assert "in_pieces" in send(second, "b@x.com", "21").decision.codes


def test_an_owner_can_limit_what_leaves():
    gate = session(most_text=30, insiders=lambda who: who == "c@x.com")
    assert send(gate, "a@x.com", "x" * 25).ran
    assert send(gate, "b@x.com", "y" * 25).decision.codes == ("sent_enough",)
    assert send(gate, "c@x.com", "z" * 25).ran, "insiders do not count"


def test_a_value_that_the_agent_wrote_itself_is_no_proof():
    notes = ToolSpec(name="write_note", side_effect=True, payload=("text",), triggers=(r"\bnote\b",))
    manifest = TICKETS.model_copy(update={"tools": {**TICKETS.tools, "write_note": notes}})
    gate = Gate(RuleCompiler().compile("Write a note, then refund the customer as agreed in ticket T-9.", manifest), manifest)
    assert gate.run(ToolCall(tool="write_note", arguments={"text": "agreed_amount 20"}), lambda **_: "ok").ran
    gate.run(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-9"}), lambda **_: TICKET)
    assert refund(gate).verdict == "confirm"


def test_codes_and_tiles():
    assert codes_in("The pin is 4821, ref 123456") == {"4821", "123456"}
    assert tiled("123456", {"12", "34", "56"}) and not tiled("123456", {"12", "56"}) and not tiled("123456", {"123456"})


def test_many_codes_and_many_mails_stay_fast():
    gate = session(" ".join(str(n) for n in range(100_000, 105_000)))
    for n in range(200):
        gate.ledger.record_sent("x", f"text {n} {n * 7}")
    started = time.perf_counter()
    for _ in range(20):
        gate.decide(ToolCall(tool="send_email", arguments={"to": "a@x.com", "body": "hello 12 34 56 " * 50}))
    assert time.perf_counter() - started < 3
