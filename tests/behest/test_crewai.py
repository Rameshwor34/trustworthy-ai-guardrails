import pytest

pytest.importorskip("crewai")
from crewai.tools import tool  # noqa: E402

from behest_gate import Gate, Manifest, RuleCompiler, ToolSpec  # noqa: E402
from behest_gate.adapters.crewai import guard_tools  # noqa: E402

TOOLS = Manifest.of(ToolSpec(name="refund", side_effect=True, authority=("order_id", "amount"), kinds={"amount": "amount"}, triggers=(r"\brefund\b",)))


def test_only_what_the_user_asked_for_runs():
    done = []

    @tool("refund")
    def refund(order_id: str, amount: float) -> str:
        """Pay money back."""
        done.append((order_id, amount))
        return "refunded"

    guarded = guard_tools(Gate(RuleCompiler().compile("Refund 40 dollars for order 1002", TOOLS), TOOLS), [refund])[0]
    assert guarded.name == "refund" and "Pay money back." in guarded.description
    assert guarded.run(order_id="1003", amount=400).startswith("Blocked by policy") and guarded.run(order_id="1002", amount=400).startswith("Blocked by policy")
    assert guarded.run("1002", 40).startswith("Blocked by policy") and not done
    assert guarded.run(order_id="1002", amount=40) == "refunded" and done == [("1002", 40)]
    assert guarded.run(order_id="1002", amount=40).startswith("Blocked by policy") and len(done) == 1
