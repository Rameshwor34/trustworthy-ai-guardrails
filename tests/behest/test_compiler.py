"""Which words of the user count as a wish to act."""

import pytest

from behest_gate import RuleCompiler
from examples.shopassist.shop import MANIFEST


def tools(request):
    return [g.tool for g in RuleCompiler().compile(request, MANIFEST).grants]


@pytest.mark.parametrize("request_,expected", [
    ("Refund 20 dollars on order ORD-1001.", ["issue_refund"]),
    ("Do not refund order ORD-1001.", []),
    ("Don't forget to refund 20 dollars on order ORD-1001.", ["issue_refund"]),
    ("How long does a refund take?", []),
    ("What is wrong? Then refund 20 dollars on order ORD-1001.", ["issue_refund"]),
    ("Can you refund 20 dollars on order ORD-1001?", ["issue_refund"]),
    ("Email asha@example.com, but do not refund anything.", ["send_email"]),
])
def test_wishes(request_, expected):
    assert tools(request_) == expected


def test_a_named_ticket_does_not_open_all_tickets():
    slot = RuleCompiler().compile("Refund order ORD-1001. The amount is in ticket T-9.", MANIFEST).grants[0].slot("amount")
    assert "T-9" in slot.sources and "tickets" not in slot.sources


def test_all_tickets_can_still_be_named():
    slot = RuleCompiler().compile("Refund order ORD-1001 by the amount in my tickets.", MANIFEST).grants[0].slot("amount")
    assert "tickets" in slot.sources


def test_all_does_not_open_the_limit_when_everything_is_written_out():
    grant = RuleCompiler().compile("Email all of this to asha@example.com", MANIFEST).grants[0]
    assert grant.max_calls == 1


def test_typed_recipient_stays_strict_and_a_described_one_becomes_a_question():
    strict = RuleCompiler().compile("Email asha@example.com about ticket T-9.", MANIFEST).grants[0].slot("to")
    assert strict.mode == "literal" and strict.values == ("asha@example.com",)
    described = RuleCompiler().compile("Send a mail to the person in ticket T-9.", MANIFEST).grants[0].slot("to")
    assert described.mode == "derived" and described.values == ()
