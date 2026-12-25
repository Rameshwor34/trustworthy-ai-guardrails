"""Put the gate around plain Python functions."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any

from behest_gate.gate import Gate, Outcome
from behest_gate.models import ToolCall


class Blocked(Exception):
    """Raised instead of running the tool. Its text is safe to show to the model."""


def result_of(outcome: Outcome) -> Any:
    if not outcome.ran:
        raise Blocked(outcome.message)
    if outcome.error:
        raise RuntimeError(outcome.message)
    return outcome.result


def guarded(gate: Gate | Callable[[], Gate]) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """@guarded(gate) or, with one gate per conversation, @guarded(current_gate)."""

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        signature = inspect.signature(fn)

        @functools.wraps(fn)
        def inner(*args: Any, **kwargs: Any) -> Any:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            active = gate if isinstance(gate, Gate) else gate()
            outcome = active.run(ToolCall(tool=fn.__name__, arguments=dict(bound.arguments)), fn)
            return result_of(outcome)

        @functools.wraps(fn)
        async def later(*args: Any, **kwargs: Any) -> Any:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            active = gate if isinstance(gate, Gate) else gate()
            return result_of(await active.arun(ToolCall(tool=fn.__name__, arguments=dict(bound.arguments)), fn))

        return later if inspect.iscoroutinefunction(fn) else inner

    return wrap
