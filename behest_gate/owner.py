"""Rules of the owner that hold for every message. They can only refuse or ask for more, never allow."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from behest_gate.models import ToolCall
from behest_gate.normalize import as_amount

HOUR, DAY, WEEK = 3600.0, 86400.0, 604800.0
_FIELDS = ("never", "most", "per_hour", "per_day", "per_week", "typed_above", "two_people_above")


class Store:
    """What already ran, in a small database, so that a budget survives a restart and counts for all gates."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        import sqlite3  # here, because Python in a browser has no database

        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, timeout=30, isolation_level=None)
        self._db.execute("CREATE TABLE IF NOT EXISTS ran (at REAL, tool TEXT, name TEXT, amount TEXT, person TEXT)")
        self._db.execute("CREATE INDEX IF NOT EXISTS ran_name ON ran (name, at)")

    def count(self, name: str, since: float) -> int:
        with self._lock:
            return int(self._db.execute("SELECT COUNT(*) FROM ran WHERE name = ? AND at > ?", (name, since)).fetchone()[0])

    def total(self, name: str, since: float) -> Decimal:
        with self._lock:
            return sum((Decimal(a) for (a,) in self._db.execute("SELECT amount FROM ran WHERE name = ? AND at > ?", (name, since))), Decimal(0))

    def together(self, work: Callable[[], bool], rows: Callable[[], Iterable[tuple[Any, ...]]]) -> bool:
        """Look and write in one step: two gates at once cannot both use the last of a budget."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                good = work()
                if good:
                    self._db.executemany("INSERT INTO ran VALUES (?, ?, ?, ?, ?)", list(rows()))
                self._db.execute("COMMIT")
                return good
            except BaseException:
                self._db.execute("ROLLBACK")
                raise


class OwnerRules:
    """Keep one object for all gates, so that the limits count over all messages. With `store` they also survive a restart.

    OwnerRules(never={"delete_all"}, most={"pay.amount": 500}, per_hour={"send_mail": 20}, per_day={"pay.amount": 2000},
               typed_above={"pay.amount": 100}, two_people_above={"pay.amount": 1000}, store="behest.db",
               roles={"trainee": {"never": ["pay"]}}, role="trainee")

    A role can only be stricter: its rules count as well as the general ones. A role that is not in the list may change nothing.
    """

    def __init__(self, never: Any = (), most: Mapping[str, float] | None = None, per_hour: Mapping[str, int] | None = None,
                 clock: Callable[[], float] | None = None, *, per_day: Mapping[str, float] | None = None, per_week: Mapping[str, float] | None = None,
                 typed_above: Mapping[str, float] | None = None, two_people_above: Mapping[str, float] | None = None,
                 roles: Mapping[str, Mapping[str, Any]] | None = None, role: str | None = None, person: str = "",
                 store: str | Path | Store | None = None) -> None:
        self._rules = [{"never": never, "most": most, "per_hour": per_hour, "per_day": per_day, "per_week": per_week,
                        "typed_above": typed_above, "two_people_above": two_people_above}]
        self._roles, self.role, self.person = dict(roles or {}), role, person
        for name, rules in self._roles.items():
            if unknown := set(rules) - set(_FIELDS):
                raise ValueError(f"unknown rules for the role {name}: {', '.join(sorted(unknown))}")
        self._no_role = bool(self._roles) and role not in self._roles
        if role in self._roles:
            self._rules.append(dict(self._roles[role]))
        for rules in self._rules:
            for field in ("most", "per_day", "per_week", "typed_above", "two_people_above"):
                for name, top in (rules.get(field) or {}).items():
                    if "." not in name or as_amount(top) is None:
                        raise ValueError(f"{field} needs tool.argument and a number, not {name}: {top}")
        self._clock = clock or time.time
        self.counts_in_memory = not store and any(r.get(f) for r in (*self._rules, *self._roles.values()) for f in ("per_hour", "per_day", "per_week"))
        self._store = store if isinstance(store, Store) else Store(store or ":memory:")

    def for_person(self, person: str, role: str | None) -> OwnerRules:
        """The same rules and the same counts for one person."""
        made = object.__new__(OwnerRules)
        made.__dict__.update(self.__dict__)
        made._rules, made.role, made.person = self._rules[:1], role, person
        made._no_role = bool(self._roles) and role not in self._roles
        if role in self._roles:
            made._rules = [*made._rules, dict(self._roles[role])]
        return made

    def _amounts(self, call: ToolCall, field: str) -> Iterable[tuple[str, str, Decimal | None, Any]]:
        for rules in self._rules:
            for name, top in (rules.get(field) or {}).items():
                tool, _, arg = name.rpartition(".")
                if tool == call.tool and call.arguments.get(arg) is not None:
                    yield name, arg, as_amount(call.arguments[arg]), top

    def check(self, call: ToolCall) -> str:
        """Why this call is against the rules, or nothing."""
        if self._no_role:
            return "your role is not known here"
        for rules in self._rules:
            if call.tool in (rules.get("never") or ()):
                return "the owner has switched this tool off" + (f" for the role {self.role}" if rules is not self._rules[0] else "")
        for _, arg, amount, top in self._amounts(call, "most"):
            if amount is None or not 0 <= amount <= as_amount(top):  # type: ignore[operator]
                return f"the owner allows {arg} from 0 to {top}"
        now = self._clock()
        for rules in self._rules:
            most = (rules.get("per_hour") or {}).get(call.tool)
            if most is not None and self._store.count(call.tool, now - HOUR) >= most:
                return f"the owner allows {most} calls an hour"
        for field, span, word in (("per_day", DAY, "in 24 hours"), ("per_week", WEEK, "in 7 days")):
            for name, arg, amount, top in self._amounts(call, field):
                if amount is None or amount < 0 or self._store.total(name, now - span) + amount > as_amount(top):  # type: ignore[operator]
                    return f"the owner allows {arg} up to {top} {word}, all calls together"
        return ""

    def wants_typing(self, call: ToolCall) -> bool:
        return any(amount is None or amount > as_amount(top) for _, _, amount, top in self._amounts(call, "typed_above"))  # type: ignore[operator]

    def wants_two(self, call: ToolCall) -> bool:
        return any(amount is None or amount > as_amount(top) for _, _, amount, top in self._amounts(call, "two_people_above"))  # type: ignore[operator]

    def ran(self, call: ToolCall) -> bool:
        """Count the call before it runs. False if another gate has used up the rest meanwhile."""
        def rows() -> Iterable[tuple[Any, ...]]:
            now = self._clock()
            yield now, call.tool, call.tool, "0", self.person
            seen = set()
            for field in ("per_day", "per_week"):
                for name, _, amount, _ in self._amounts(call, field):
                    if name not in seen and amount is not None:
                        seen.add(name)
                        yield now, call.tool, name, str(amount), self.person

        return self._store.together(lambda: not self.check(call), rows)
