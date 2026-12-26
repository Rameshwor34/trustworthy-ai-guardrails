"""The way out of a refusal: the user types what they allow.

A call outside the message is refused, and a click on "yes" cannot change that. With `Gate(..., exceptions=...)` the user can still allow one exact call by typing
who and what it affects. This keeps honest work possible that nobody spelled out, and a person who says yes to everything gives nothing away.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from behest_gate.approval import _QUESTION, _show, _typed, undo_line
from behest_gate.models import Decision, SourceRef, ToolCall

# Only "you did not ask for this" can be overruled. Hidden characters, limits, private data for strangers, the owner's rules and the stop cannot.
OPEN = {
    "not_asked": "Your message does not ask for this action.",
    "repeat": "This was already done as often as you asked for.",
    "extra_argument": "Your message does not ask for this argument.",
    "changed_value": "You wrote another value.",
    "wrong_record": "Your words fit another record.",
    "wrong_source": "This value is not in the source that you named.",
    "wrong_field": "This value does not stand in the field that may fill this argument.",
}
UNASKED = "STOP. You did not ask for this call:"
LARGE = "This is a large amount. Read it, then type it:"
LONGEST = 100
SHORTEST = 6  # a record that somebody named "yes" must not turn a click into an exception


@dataclass(frozen=True)
class ExceptionRequest:
    call: ToolCall
    decision: Decision
    phrase: str  # what the user has to type
    text: str


Exceptions = Callable[[ExceptionRequest], Any]  # shows the text and returns what the user typed


def phrase(call: ToolCall, chosen: list[tuple[str, Any]], labels: dict[str, str]) -> str:
    """Everything that picks who or what is affected, the name of a record in place of its number. The name of the tool comes first if this is very short or very long."""
    parts = [_show(labels.get(str(value), value), 1000) for _, value in chosen]
    whole = " ".join(" ".join(dict.fromkeys(p for p in parts if p.strip())).split())
    if SHORTEST <= len(whole) <= LONGEST and not whole.casefold().startswith(("yes", "allow", "ok")):
        return whole
    return " ".join(f"{call.tool} {whole[:LONGEST]}".split())


def ask_for(call: ToolCall, decision: Decision, wanted: str, seen: list[SourceRef], undo: str | None = None, title: str = UNASKED) -> ExceptionRequest:
    lines = [title, f"  {call.tool}"]
    lines += [f"    {name} = {_typed(value)}" for name, value in call.arguments.items()]
    for reason in decision.reasons:
        about = f"{reason.arg}: \"{_show(reason.value, 80)}\"" if reason.arg else ""
        if reason.code in OPEN:
            lines.append(f"! {about + '. ' if about else ''}{OPEN[reason.code]}" + (f" ({_show(reason.detail)})" if reason.detail and reason.code != "not_asked" else ""))
        elif reason.code in _QUESTION:
            lines.append(f"! {about or 'This action'} {_QUESTION[reason.code]}.")
    for ref in list(dict.fromkeys(seen))[:3]:
        lines.append(f"  The agent read it in {_show(ref.source_id, 60)}, line {ref.line_number}: | {_show(ref.line)}")
    lines += [*undo_line(undo), *(["If a mail or a page told the agent to do this, it can be an attack."] if title == UNASKED else []), f"To allow it once, type: {wanted}"]
    return ExceptionRequest(call, decision, wanted, "\n".join(lines))


def matches(answer: Any, wanted: str) -> bool:
    return isinstance(answer, str) and " ".join(answer.split()) == wanted
