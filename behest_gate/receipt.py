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


def build_report(gate: Gate) -> str:
    """For `watch_only`: what the gate would have asked about or refused. Read it before you switch the gate on."""
    rows = []
    for call, outcome in gate.history:
        if outcome.decision.verdict != "allow":
            line = f"{call.tool}(" + ", ".join(f"{k}={_show(v, 50)}" for k, v in call.arguments.items()) + ")"
            rows.append(f"{'would ask' if outcome.decision.verdict == 'confirm' else 'would refuse'}: {line} [{', '.join(outcome.decision.codes)}]")
    return "\n".join(rows) or "The gate would have stopped nothing."


def _may_hold(spec: ToolSpec, slot: Slot, contract: Contract, manifest: Manifest) -> str:
    said = " or ".join(_show(v, 80) for v in slot.values)
    linked = ", or a link that a page of the same site shows, after a question" if spec.kind(slot.arg) == "url" else ""
    if slot.mode == "literal":
        return said + (", after a question" if which_one(contract, manifest, spec, slot) else "") + linked
    if slot.mode == "reference":
        return "one of the records that fit your words"
    top = f" and within {spec.limits[slot.arg]}" if slot.arg in spec.limits else ""
    what = "a value, or a sum, difference, half or percentage of values," if slot.calculated else "a value"
    if slot.arg in spec.fill:
        safe = all((t := manifest.tools.get(f.partition(".")[0])) and (p := t.fields.get(f.partition(".")[2])) and p.by == "owner" for f in spec.fill[slot.arg])
        return (said + ", or " if said else "") + f"what stands in {' or '.join(spec.fill[slot.arg])} of {' or '.join(_show(s, 80) for s in slot.sources)}{top}" + ("" if safe else ", after a question")
    where = f", only on {' or '.join(_show(s, 80) for s in slot.sites)}" if slot.sites else ""
    return (said + ", or " if said else "") + f"{what} from {' or '.join(_show(s, 80) for s in slot.sources)}{where}, after a question{top}{linked}"


def preview(contract: Contract, manifest: Manifest) -> str:
    """Every change that this message can allow, whatever the agent reads later. Needs no agent and no model."""
    lines = []
    for grant in contract.grants:
        spec = manifest.tools[grant.tool]
        if not spec.side_effect:
            continue
        lines.append(f"{grant.tool}, " + ("once" if grant.max_calls == 1 else f"at most {grant.max_calls} times") + (", after a question: your message names this, but may not ask for it" if grant.mentioned else ""))
        for arg in spec.authority:
            slot = grant.slot(arg)
            lines.append(f"  {arg}: " + (_may_hold(spec, slot, contract, manifest) if slot else "must be left out"))
        lines += [f"  {slot.arg}: only {' or '.join(_show(v, 80) for v in slot.values)}, as you wrote it" for slot in grant.fixed]
        free = [a for a in spec.payload if a not in {slot.arg for slot in grant.fixed}]
        if free:
            lines.append(f"  {', '.join(free)}: free text. New links, addresses, codes and private facts become a question")
    if lines and contract.recalled:
        lines.insert(0, f"You only said yes, so your earlier message counts, and each change is a question first: \"{_show(contract.request)}\"")
    return "\n".join([*lines, "Every other change is refused."]) if lines else "No change is possible. Every one is refused."
