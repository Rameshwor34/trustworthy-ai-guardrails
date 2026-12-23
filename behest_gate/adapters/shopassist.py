"""Wraps ShopAssist's AgentActionExecutor, the one point that every tool call passes."""

from __future__ import annotations

from typing import Any, Protocol

from behest_gate.gate import Gate
from behest_gate.models import ToolCall


class Executor(Protocol):
    def execute(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class GatedExecutor:
    def __init__(self, inner: Executor, gate: Gate) -> None:
        self._inner, self.gate = inner, gate

    def execute(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]:
        def tool(**final: Any) -> dict[str, Any]:
            observation = self._inner.execute(action, final)
            if not observation.get("success"):
                raise RuntimeError(observation.get("error", "the tool failed"))
            return observation

        outcome = self.gate.run(ToolCall(tool=action, arguments=arguments), tool)
        if outcome.ran and not outcome.error:
            return outcome.result
        return {"success": False, "error": outcome.message}
