"""Put the gate around CrewAI tools: Agent(..., tools=guard_tools(gate, tools)). Needs crewai."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from crewai.tools import BaseTool

from behest_gate.gate import Gate
from behest_gate.models import ToolCall


def guard_tools(gate: Gate | Callable[[], Gate], tools: Iterable[BaseTool]) -> list[BaseTool]:
    """The same names, descriptions and arguments. A refusal comes back as the tool's answer. Give a function if one crew serves many messages: each needs its own gate."""
    return [_guard(gate, tool) for tool in tools]


def _never(*_: Any) -> bool:
    """An earlier answer must not stand in for a new decision, so nothing is cached."""
    return False


def _guard(gate: Gate | Callable[[], Gate], tool: BaseTool) -> BaseTool:
    class Guarded(BaseTool):
        def _run(self, *args: Any, **arguments: Any) -> Any:
            if args:  # a value without a name cannot be judged
                return "Blocked by policy: bad_call. Name every argument."
            active = gate if isinstance(gate, Gate) else gate()
            outcome = active.run(ToolCall(tool=tool.name, arguments=arguments), lambda **final: tool.run(**final))
            return outcome.result if outcome.ran and not outcome.error else outcome.message  # in the form it had

    return Guarded(name=tool.name, description=tool.description, args_schema=tool.args_schema, result_as_answer=tool.result_as_answer, cache_function=_never)
