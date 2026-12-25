"""Put the gate around the function tools of the OpenAI Agents SDK: Agent(name=..., tools=guard_tools(gate, tools)).

Needs openai-agents. Tools that run on the side of the model's provider, such as hosted web search, never pass through your program, so no gate can see them.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable, Iterable
from typing import Any

from agents import FunctionTool

from behest_gate.adapters.mcp import read_json
from behest_gate.gate import Gate, refusal
from behest_gate.models import ToolCall


def guard_tools(gate: Gate | Callable[[], Gate], tools: Iterable[Any]) -> list[Any]:
    """The same names, descriptions and arguments. A refusal comes back as the tool's answer, so the agent can go on.

    Give a function instead of a gate if one agent serves many messages: each message needs its own gate.
    """
    return [_guard(gate, tool) for tool in tools]


def _guard(gate: Gate | Callable[[], Gate], tool: Any) -> Any:
    if not isinstance(tool, FunctionTool):
        raise ValueError(f"{getattr(tool, 'name', tool)} is not a function tool, so its calls cannot be judged here")

    async def judged(context: Any, text: str) -> Any:
        try:
            arguments = read_json(text or "{}")
            call = ToolCall(tool=tool.name, arguments=arguments)
        except ValueError:
            return refusal("bad_call")
        active = gate if isinstance(gate, Gate) else gate()

        async def run(**final: Any) -> Any:
            return await tool.on_invoke_tool(context, json.dumps(final, ensure_ascii=False))

        outcome = await active.arun(call, run)
        return outcome.result if outcome.ran and not outcome.error else outcome.message

    return dataclasses.replace(tool, on_invoke_tool=judged)
