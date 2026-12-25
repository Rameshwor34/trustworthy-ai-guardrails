"""The gate around function tools of the OpenAI Agents SDK, without any model."""

import asyncio

import pytest

agents = pytest.importorskip("agents")

from behest_gate import Gate, RuleCompiler  # noqa: E402
from behest_gate.adapters.openai_agents import guard_tools  # noqa: E402
from behest_gate.gate import refusal  # noqa: E402
from examples.shopassist.shop import MANIFEST, ShopExecutor  # noqa: E402


def test_only_the_call_that_was_asked_for_runs():
    ran = []

    @agents.function_tool
    async def issue_refund(order_id: str, amount: float) -> str:
        """Pay money back."""
        ran.append((order_id, amount))
        return "done"

    gate = Gate(RuleCompiler().compile("Refund 20 dollars on order ORD-1001", MANIFEST), MANIFEST, **ShopExecutor().guards())
    [tool] = guard_tools(gate, [issue_refund])
    context = agents.tool_context.ToolContext(context=None, tool_name="issue_refund", tool_call_id="1", tool_arguments="{}")

    def call(text):
        return asyncio.run(tool.on_invoke_tool(context, text))

    assert call('{"order_id": "ORD-1001", "amount": 79.99}') == refusal("changed_value")
    assert call('{"order_id": "ORD-1001", "amount": 20, "amount": 79.99}') == refusal("bad_call")
    assert ran == []
    assert call('{"order_id": "ORD-1001", "amount": 20}') == "done"
    assert ran == [("ORD-1001", 20)]


def test_a_tool_that_runs_elsewhere_is_not_accepted():
    with pytest.raises(ValueError, match="cannot be judged"):
        guard_tools(None, [agents.WebSearchTool()])
