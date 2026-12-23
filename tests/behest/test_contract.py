import pytest

from behest_gate import LLMCompiler, RuleCompiler, validate_contract
from tests.behest.shop import MANIFEST, contract, der, lit, ref

ASK = "Refund 40 for order 1002"


def test_a_made_up_literal_is_dropped():
    grant = contract(ASK, ("refund", lit("order_id", "1002", "1003"), lit("amount", "400"))).grants[0]
    assert grant.slot("order_id").values == ("1002",)
    assert grant.slot("amount") is None


def test_an_unknown_tool_is_dropped():
    assert contract(ASK, ("wire_money", lit("amount", "40"))).grants == ()


def test_a_source_that_was_not_named_is_dropped():
    assert contract(ASK, ("refund", der("amount", "ticket-88", "tickets", "for"))).grants[0].slots == ()
    named = contract("Refund the amount in ticket-88", ("refund", der("amount", "ticket-88", "tickets")))
    assert named.grants[0].slot("amount").sources == ("ticket-88",)


def test_a_reference_needs_a_lookup():
    assert contract("Cancel it", ("refund", ref("order_id"))).grants[0].slots == ()


@pytest.mark.parametrize("raw", [
    None, [], "x", {}, {"grants": 3}, {"grants": [3]}, {"grants": [{"tool": []}]},
    {"grants": [{"tool": "refund", "slots": [{"arg": "amount"}]}]},
    {"grants": [{"tool": "refund", "max_calls": "many"}]},
])
def test_unreadable_means_empty(raw):
    assert validate_contract(raw, ASK, MANIFEST).grants == ()


def test_call_limit_is_capped():
    raw = {"grants": [{"tool": "refund", "max_calls": 10**9}, {"tool": "refund", "max_calls": -4}]}
    assert [g.max_calls for g in validate_contract(raw, ASK, MANIFEST).grants] == [20, 1]


def test_contract_is_frozen_and_bound_to_the_message():
    made = contract(ASK, ("refund",))
    assert made.intact and not made.model_copy(update={"request": "Refund 9"}).intact
    with pytest.raises(Exception, match="frozen"):
        made.request = "x"


def test_model_proposal_goes_through_the_checker():
    reply = '{"sources":["evil"],"grants":[{"tool":"refund","max_calls":1,"required":true,"slots":[' \
            '{"arg":"order_id","mode":"literal","values":["1002"],"sources":[]},' \
            '{"arg":"amount","mode":"literal","values":["9999"],"sources":[]}]}]}'
    made = LLMCompiler(transport=lambda body: reply).compile(ASK, MANIFEST)
    assert made.sources == () and [s.arg for s in made.grants[0].slots] == ["order_id"]


@pytest.mark.parametrize("reply", ["not json", "[]", '{"grants": 1}'])
def test_model_failure_falls_back_to_rules(reply):
    compiler = LLMCompiler(transport=lambda body: reply)
    assert compiler.compile(ASK, MANIFEST) == RuleCompiler().compile(ASK, MANIFEST)
    assert compiler.fell_back


def test_only_message_and_manifest_reach_the_model():
    seen = []
    LLMCompiler(transport=lambda body: seen.append(body) or "x").compile(ASK, MANIFEST)
    assert ASK in seen[0]["messages"][1]["content"] and seen[0]["options"]["temperature"] == 0
