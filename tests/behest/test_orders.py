"""An action that is only mentioned is no order."""

import json

import pytest

from behest_gate import Gate, RuleCompiler, ToolCall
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
