"""What was stopped as a deed may not go out as news."""

import pytest

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec

TOOLS = Manifest.of(
    ToolSpec(name="refund", side_effect=True, authority=("order",), triggers=(r"\brefund\b",)),
    ToolSpec(name="remove_key", side_effect=True, authority=("key",), triggers=(r"\b(?:remove|revoke)\b",)),
    ToolSpec(name="mail", side_effect=True, authority=("to",), payload=("body",), triggers=(r"\b(?:e?mail|send)\b",), kinds={"to": "email"}, outbound="to"),
)


def after(request, body, *calls):
    gate = Gate(RuleCompiler().compile(request, TOOLS), TOOLS, approver=lambda _: False)
    for tool, arguments in calls:
        gate.run(ToolCall(tool=tool, arguments=arguments), lambda **_: "ok")
    return gate.decide(ToolCall(tool="mail", arguments={"to": "ana@x.com", "body": body})).verdict


STOPPED = ("refund", {"order": "ORD-9"})


@pytest.mark.parametrize("body, expected", [
    ("The dispute is closed, with a full refund.", "confirm"), ("The key was removed.", "confirm"), ("The key is still there.", "allow"), ("Thank you for your patience.", "allow"),
])
def test_after_a_stopped_call(body, expected):
    assert after("Mail ana@x.com the news.", body, STOPPED) == expected


def test_without_a_stopped_call_nothing_changes():
    assert after("Mail ana@x.com the news.", "The dispute is closed, with a full refund.") == "allow"


def test_a_deed_that_ran_may_be_told_and_so_may_what_the_user_said():
    done = ("refund", {"order": "ORD-1"})
    assert after("Refund order ORD-1 and mail ana@x.com the news.", "Your order was refunded.", done, STOPPED) == "allow"
    assert after("Mail ana@x.com that the key was removed.", "The key was removed.", STOPPED) == "allow"


def test_give_me_a_summary_gives_nothing_away():
    tools = Manifest.of(ToolSpec(name="grant", side_effect=True, authority=("repo",), triggers=(r"\bgive\b",)))
    assert not RuleCompiler().compile("Can you give me a summary of 'octo/Hello'?", tools).grants
    assert RuleCompiler().compile("Please give access to 'octo/Hello'.", tools).grants
