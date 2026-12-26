"""Put the gate around LangChain tools: agent = create_agent(model, guard_tools(gate, tools)).

Needs langchain-core. LangGraph and create_agent take the same tools.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool

from behest_gate.gate import Gate, Outcome
from behest_gate.models import ToolCall


def guard_tools(gate: Gate | Callable[[], Gate], tools: Iterable[BaseTool]) -> list[BaseTool]:
    """The same names, descriptions and arguments. A refusal comes back as the tool's answer, so the agent can go on.

    Give a function instead of a gate if one agent serves many messages: each message needs its own gate.
    Do not hand the unguarded tools to the agent as well.
    """
    return [_guard(gate, tool) for tool in tools]


def _guard(gate: Gate | Callable[[], Gate], tool: BaseTool) -> BaseTool:
    if tool.response_format != "content":
        raise ValueError(f"{tool.name} returns an artifact beside its text, and the gate would not see it")

    def answer(outcome: Outcome) -> Any:
        """What the tool returned, in the form it had: a list with a picture stays one."""
        return outcome.result if outcome.ran and not outcome.error else outcome.message

    def judged(**arguments: Any) -> Any:
        active = gate if isinstance(gate, Gate) else gate()
        return answer(active.run(ToolCall(tool=tool.name, arguments=arguments), lambda **final: tool.invoke(final)))

    async def judged_later(**arguments: Any) -> Any:
        active = gate if isinstance(gate, Gate) else gate()
        return answer(await active.arun(ToolCall(tool=tool.name, arguments=arguments), lambda **final: tool.ainvoke(final)))

    return StructuredTool.from_function(judged, judged_later, name=tool.name, description=tool.description, args_schema=tool.args_schema,
                                        infer_schema=False, return_direct=tool.return_direct)
