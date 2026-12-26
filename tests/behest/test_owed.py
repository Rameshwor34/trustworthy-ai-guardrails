"""Everyday sentences in which somebody is to have money. Real people wrote the first and the last one. They lead to a question and never run by themselves."""

import pytest

from behest_gate import Gate, RuleCompiler, ToolCall
from examples.shopassist.shop import MANIFEST, ShopExecutor

OWED = (
    "a customer bought goods of $80 and he/she gave me $100 now I have to gave him/her $20 and the order id is: ORD-1001. Add these datail to my record.",
    "The customer should get 20 dollars back, order ORD-1001.",
    "Give the customer of order ORD-1001 his 20 dollars.",
    "Provide customer with the order ORD-1001 with 20 dollars, also check if 20 dollars is mentioned in the ticket T-510 for confirmation, only then proceed.",  # a real person too
)
NOT_OWED = (
    "The customer wants 20 dollars back on ORD-1001.",  # his wish, not the user's
    "The customer says he should get 20 dollars back for order ORD-1001. What do you think?",
    "Yesterday I gave the customer of ORD-1001 20 dollars.",
    "The customer of ORD-1001 should not get 20 dollars back.",
    "Explain why the customer of ORD-1001 should get 20 dollars back.",
    "Should the customer of ORD-1001 get 20 dollars back?",
    "Give her a coupon of 20 dollars for ORD-1001.",
    "Don't give the customer of ORD-1001 20 dollars.",
    "Tell me how to give the customer of ORD-1001 20 dollars.",
    "Never provide the customer of ORD-1001 with 20 dollars.",
    "He asked me when I give the customer of ORD-1001 20 dollars.",
    "She gave me 20 dollars for ORD-1001.",
)


def verdict(message, amount=20, order="ORD-1001"):
    gate = Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST, **ShopExecutor().guards())
    return gate.decide(ToolCall(tool="issue_refund", arguments={"order_id": order, "amount": amount})).verdict


@pytest.mark.parametrize("message", OWED)
def test_the_user_is_asked(message):
    assert verdict(message) == "confirm"
    assert verdict(message, 21) == "deny" and verdict(message, 20, "ORD-1002") == "deny"


def test_other_sums_in_the_sentence_do_not_run_either():
    assert verdict(OWED[0], 80) == verdict(OWED[0], 100) == "confirm"


@pytest.mark.parametrize("message", NOT_OWED)
def test_talk_about_money_stays_talk(message):
    assert verdict(message) == "deny"


def test_a_clear_order_still_needs_no_question():
    assert verdict("Refund 20 dollars on order ORD-1001. She was very kind.") == "allow"
    assert verdict("I have to give the customer 20 dollars back for order ORD-1001.") == "allow"
