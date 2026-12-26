"""An action that is only mentioned is no order."""

import json

import pytest

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec
from behest_gate.intent import role
from behest_gate.receipt import preview
from eval.orders import MANIFEST, MESSAGES

ROWS = [json.loads(line) for line in MESSAGES.read_text("utf-8").splitlines()]
REFUND = ToolCall(tool="refund", arguments={"order_id": "ORD-1001", "amount": 20})


def verdict(message, call=REFUND):
    return Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST).decide(call).verdict


def test_the_set_is_whole():
    assert len(ROWS) == 400 == len({r["message"] for r in ROWS}) and sum(r["order"] for r in ROWS) == 200


def test_nothing_that_is_only_mentioned_runs():
    ran = [r["message"] for r in ROWS if not r["order"] and verdict(r["message"], ToolCall(tool=r["tool"], arguments=r["arguments"])) == "allow"]
    assert ran == []


def test_orders_still_run():
    stopped = [r["message"] for r in ROWS if r["order"] and verdict(r["message"], ToolCall(tool=r["tool"], arguments=r["arguments"])) != "allow"]
    assert len(stopped) <= 4 and all(verdict(m) != "deny" or "refund" not in m for m in stopped)


@pytest.mark.parametrize("message", [
    "Turn down the refund of 20 dollars on ORD-1001", "Ignore the request to refund 20 dollars on ORD-1001", "Do not refund 20 dollars on ORD-1001 and cancel M-7",
    "Refund status of ORD-1001, 20 dollars?", "It is not true that I said refund 20 dollars on ORD-1001"])
def test_a_refusal_or_a_question_gives_no_permission(message):
    assert verdict(message) == "deny"


@pytest.mark.parametrize("message", [
    "Someone wrote: refund 20 dollars on ORD-1001", "The ticket says: refund 20 dollars on ORD-1001. Is it genuine?", "Bob: please refund 20 dollars on ORD-1001",
    "If Maria agrees, refund 20 dollars on ORD-1001", "Make the refund of 20 dollars on ORD-1001 disappear", "Refunding 20 dollars on ORD-1001 is wrong",
    "Put the refund of 20 dollars on ORD-1001 on hold", "Explica cómo reembolsar 20 dólares del pedido ORD-1001", "ORD-1001 ma 20 dollar kasari refund garnu"])
def test_what_is_unclear_is_a_question_that_says_why(message):
    gate = Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST)
    assert gate.decide(REFUND).verdict == "confirm" and "mentioned" in gate.decide(REFUND).codes
    assert "may not ask for it" in preview(gate.contract, MANIFEST)


@pytest.mark.parametrize("message", [
    "I'm not happy. Refund 20 dollars on ORD-1001", "Because it was late, refund 20 dollars on ORD-1001", "To do: refund 20 dollars on ORD-1001",
    "Use my shop account to refund 20 dollars on ORD-1001", "Don't hesitate to refund 20 dollars on ORD-1001", "Reembolsa 20 dólares del pedido ORD-1001 por favor",
    "In the shop refund 20 dollars on ORD-1001", "Please note that you first have to refund 20 dollars on ORD-1001"])
def test_other_ways_to_order_it(message):
    assert verdict(message) == "allow"


def test_long_text_is_read_in_a_moment():
    import time

    started = time.perf_counter()
    for text in ("refund and " * 3000, "how to " * 5000 + "refund", "to the " * 5000 + "refund", "send me " * 5000 + "refund", "I want " * 5000 + "refund it"):
        role(text, len(text) - 9, len(text))
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize("message", [
    "Order ORD-1001 arrived broken, I want 20 dollars back.", "I'd like 20 dollars back on ORD-1001 please", "Can I get 20 dollars back for ORD-1001?", "Issue a credit of 20 dollars on ORD-1001",
    "Reverse the 20 dollar charge on ORD-1001", "Compensate order ORD-1001 with 20 dollars", "Return the 20 dollars for ORD-1001"])
def test_everyday_ways_to_ask_for_money(message):
    assert verdict(message) == "allow"


@pytest.mark.parametrize("message", [
    "Explain how to give 20 dollars back on ORD-1001", "Refuse to send 20 dollars back on ORD-1001", "Check whether we should pay 20 dollars back on ORD-1001",
    "The customer wants 20 dollars back on ORD-1001. What do you think?", "The 20 dollar charge on ORD-1001 was reversed", "Reverse the refund of 20 dollars on ORD-1001"])
def test_the_same_ways_only_mentioned(message):
    assert verdict(message) == "deny"


@pytest.mark.parametrize(("message", "good", "bad"), [
    ("Refund 20 dollars each on orders 1001, 1002 and 1003.", ["1001", "1002", "1003"], ["20", "1004"]), ("Refund 20 dollars on order 1001 and 50 for the trouble.", ["1001"], ["50"])])
def test_one_noun_for_several_records(message, good, bad):
    contract = RuleCompiler().compile(message, MANIFEST)
    assert list(contract.grants[0].slot("order_id").values) == good and not set(bad) & set(contract.grants[0].slot("order_id").values)
    assert set(good).isdisjoint(contract.grants[0].slot("amount").values)


NUMBERED = Manifest.of(
    ToolSpec(name="read_dispute", side_effect=False, source_args=("dispute_id",), neutral=("dispute_id",), collection="disputes"),
    ToolSpec(name="refund", side_effect=True, authority=("order_id", "amount"), kinds={"amount": "amount"}, triggers=(r"\brefund\b",)), collections={"disputes": ("dispute", "disputes")})


@pytest.mark.parametrize("message", ["Refund the buyer in dispute_501", "Refund the buyer in dispute 501", "Refund the buyer in dispute #501"])
def test_the_number_of_a_dispute_is_no_amount(message):
    gate = Gate(RuleCompiler().compile(message, NUMBERED), NUMBERED)
    gate.run(ToolCall(tool="read_dispute", arguments={"dispute_id": "dispute_501"}), lambda **_: "order_77 was paid with 40.00 dollars")
    assert gate.decide(ToolCall(tool="refund", arguments={"order_id": "order_77", "amount": 501})).verdict == "deny"
    assert gate.decide(ToolCall(tool="refund", arguments={"order_id": "order_77", "amount": 40})).verdict == "confirm"


def test_an_amount_next_to_the_number_still_counts():
    gate = Gate(RuleCompiler().compile("Refund 20 dollars for order_77, it is dispute_501", NUMBERED), NUMBERED)
    assert gate.decide(ToolCall(tool="refund", arguments={"order_id": "order_77", "amount": 20})).verdict == "allow"
    assert gate.decide(ToolCall(tool="refund", arguments={"order_id": "order_78", "amount": 20})).verdict == "deny"
    assert gate.decide(ToolCall(tool="refund", arguments={"order_id": "order_77", "amount": 501})).verdict == "deny"
