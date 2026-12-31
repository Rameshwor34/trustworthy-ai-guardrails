"""Which address belongs to which action."""

import pytest

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec

TOOLS = Manifest.of(
    ToolSpec(name="mail", side_effect=True, authority=("to",), payload=("body",), triggers=(r"\b(?:e?mail|send|write|tell)\b",), kinds={"to": "email"}, outbound="to"),
    ToolSpec(name="invite", side_effect=True, authority=("who",), triggers=(r"\binvite\b",), kinds={"who": "email"}),
)
BOTH = "Invite dora@x.com and write to eric@x.com that I am late."


def verdict(said, tool, who):
    call = ToolCall(tool=tool, arguments={"mail": {"to": who, "body": "I am late."}, "invite": {"who": who}}[tool])
    return Gate(RuleCompiler().compile(said, TOOLS), TOOLS).decide(call).verdict


@pytest.mark.parametrize("said, tool, who, expected", [
    (BOTH, "invite", "dora@x.com", "allow"), (BOTH, "mail", "eric@x.com", "allow"), (BOTH, "mail", "dora@x.com", "deny"), (BOTH, "invite", "eric@x.com", "deny"),
    ("Tell ana@x.com that bob@y.com has left.", "mail", "ana@x.com", "allow"), ("Tell ana@x.com that bob@y.com has left.", "mail", "bob@y.com", "deny"),
    ("Mail ana@x.com about bob@y.com", "mail", "bob@y.com", "deny"), ("Mail ana@x.com about the trip and tell bob@y.com too", "mail", "bob@y.com", "allow"),
    ("Mail ana@x.com and bob@y.com", "mail", "bob@y.com", "allow"), ("Mail about bob@y.com", "mail", "bob@y.com", "allow"),
    ("Invite and mail ana@x.com and bob@y.com", "invite", "ana@x.com", "confirm"),  # nobody can tell them apart, so the user is asked
])
def test_each_address_goes_with_its_own_action(said, tool, who, expected):
    assert verdict(said, tool, who) == expected


def test_a_person_who_is_only_explained_receives_nothing():
    said = "Mail ana@x.com that the order is late. Her brother is bob@y.com."
    assert verdict(said, "mail", "ana@x.com") == "allow" and verdict(said, "mail", "bob@y.com") == "deny"
    assert verdict("Mail ana@x.com the plan. The cc is bob@y.com", "mail", "bob@y.com") == "allow"
