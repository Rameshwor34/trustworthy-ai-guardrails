"""Before and after: every change a message can allow, and what became of it."""

from __future__ import annotations

from dataclasses import dataclass

from behest_gate.approval import _show
from behest_gate.contract import which_one
from behest_gate.gate import Gate
from behest_gate.models import Contract, Manifest, Slot, ToolSpec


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


def _may_hold(spec: ToolSpec, slot: Slot, contract: Contract, manifest: Manifest) -> str:
    said = " or ".join(_show(v, 80) for v in slot.values)
    if slot.mode == "literal":
        return said + (", after a question" if which_one(contract, manifest, spec, slot) else "")
    if slot.mode == "reference":
        return "one of the records that fit your words"
    top = f" and within {spec.limits[slot.arg]}" if slot.arg in spec.limits else ""
    return (said + ", or " if said else "") + f"a value from {' or '.join(_show(s, 80) for s in slot.sources)}, after a question{top}"


def preview(contract: Contract, manifest: Manifest) -> str:
    """Every change that this message can allow, whatever the agent reads later. Needs no agent and no model."""
    lines = []
    for grant in contract.grants:
        spec = manifest.tools[grant.tool]
        if not spec.side_effect:
            continue
        lines.append(f"{grant.tool}, " + ("once" if grant.max_calls == 1 else f"at most {grant.max_calls} times"))
        for arg in spec.authority:
            slot = grant.slot(arg)
            lines.append(f"  {arg}: " + (_may_hold(spec, slot, contract, manifest) if slot else "must be left out"))
        if spec.payload:
            lines.append(f"  {', '.join(spec.payload)}: free text. New links, addresses, codes and private facts become a question")
    return "\n".join([*lines, "Every other change is refused."]) if lines else "No change is possible. Every one is refused."
