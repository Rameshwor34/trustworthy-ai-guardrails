"""Rules of the owner that hold for every message. They can only refuse, never allow."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable, Mapping
from typing import Any

from behest_gate.models import ToolCall
from behest_gate.normalize import as_amount


class OwnerRules:
    """Keep one object for all gates, so that the hourly limits count over all messages.

    OwnerRules(never={"delete_all"}, most={"pay.amount": 500}, per_hour={"send_mail": 20})
    """

    def __init__(self, never: Any = (), most: Mapping[str, float] | None = None, per_hour: Mapping[str, int] | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._never, self._most, self._per_hour, self._clock = frozenset(never), dict(most or {}), dict(per_hour or {}), clock
        self._ran: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, call: ToolCall) -> str:
        """Why this call is against the rules, or nothing."""
        if call.tool in self._never:
            return "the owner has switched this tool off"
        for name, top in self._most.items():
            tool, _, arg = name.rpartition(".")
            if tool == call.tool and call.arguments.get(arg) is not None:
                amount = as_amount(call.arguments[arg])
                if amount is None or not 0 <= amount <= as_amount(top):
                    return f"the owner allows {arg} from 0 to {top}"
        if call.tool in self._per_hour:
            with self._lock:
                recent = sum(self._clock() - at < 3600 for at in self._ran[call.tool])
            if recent >= self._per_hour[call.tool]:
                return f"the owner allows {self._per_hour[call.tool]} calls an hour"
        return ""

    def ran(self, call: ToolCall) -> None:
        if call.tool in self._per_hour:
            with self._lock:
                times = self._ran[call.tool]
                times.append(self._clock())
                while times and self._clock() - times[0] >= 3600:
                    times.popleft()
