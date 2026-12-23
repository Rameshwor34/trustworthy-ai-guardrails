"""The closing report: what ran, what was stopped, and what was asked for but never done."""

from __future__ import annotations

from dataclasses import dataclass

from behest_gate.approval import _show
from behest_gate.gate import Gate


@dataclass(frozen=True)
class Receipt:
    done: tuple[str, ...]
    failed: tuple[str, ...]
    blocked: tuple[str, ...]
    not_done: tuple[str, ...]

    def __str__(self) -> str:
        rows = [("Done", self.done), ("Tried, with an error", self.failed), ("Blocked", self.blocked),
                ("Asked for but not done", self.not_done)]
        return "\n".join(f"{title}: " + ("; ".join(items) if items else "nothing") for title, items in rows)


def build_receipt(gate: Gate) -> Receipt:
    done, failed, blocked, completed = [], [], [], set()
    for call, outcome in gate.history:
        spec = gate.manifest.tools.get(call.tool)
        line = f"{call.tool}(" + ", ".join(f"{k}={_show(v, 50)}" for k, v in call.arguments.items()) + ")"
        if not outcome.ran:
            blocked.append(f"{line} [{', '.join(outcome.decision.codes)}]")
        elif outcome.error:
            failed.append(f"{line} [{outcome.error}]")
        else:
            completed.add(outcome.decision.grant)
            if spec and spec.side_effect:
                done.append(line)
    missing = tuple(g.tool for i, g in enumerate(gate.contract.grants) if g.required and i not in completed)
    return Receipt(tuple(done), tuple(failed), tuple(blocked), missing)
