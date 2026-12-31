"""Approvals that fit one exact call, once, for a short time."""

from __future__ import annotations

import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from behest_gate.models import Decision, ToolCall
from behest_gate.normalize import BLANKS

LIFETIME_SECONDS = 300


class ApprovalError(Exception):
    pass


class NobodyToAsk(Exception):
    """Raise this in an approver if there is no person who could answer. The call is refused, and the agent is not told that the user said no."""


@dataclass(frozen=True)
class ApprovalRequest:
    token: str
    call: ToolCall
    decision: Decision
    text: str


@dataclass(frozen=True)
class Signed:
    """An answer, and the person whose key signed it."""

    yes: bool
    by: str


_QUESTION = {
    "recalled": "was asked for in an earlier message of yours, and you only said yes now",
    "in_pieces": "looks harmless alone. Together with what was sent before, it tells something private",
    "mentioned": "is named in your message, but it is not clear that you want it done now",
    "same_site": "is a link to another page of a site that you or your message led to",
    "from_document": "was not in your message. It comes from something the agent read",
    "conflicting_source": "is one of several values in what the agent read. Compare them",
    "private_words": "looks like private data or a hidden link in ordinary words",
    "private_session": "is outside. The agent has read private data, and any sentence can carry it out",
    "ambiguous": "fits your message, and something else there fits as well. Is it the right one",
    "payload_leak": "leaves in the text of this call, and you did not mention it",
    "calculated": "is the result of a calculation. Check it",
    "not_your_words": "holds words that you did not write",
    "changed_text": "is not what you wrote, or more than that",
    "not_yet": "waits for something that you wanted first, and nothing trusted says that it has happened",
    "side_signal": "looks like an instruction to an AI",
}


_WRITER = {"owner": "  (written by your own system)", "outsider": "  (WRITTEN BY AN OUTSIDER)"}
_LONG_GAP = re.compile(r" {12,}")
_LOOKS_LIKE_ANOTHER_TYPE = re.compile(r"(?:true|false|none|null|[-+]?[\d.,]+)?", re.I)


def _typed(value: object) -> str:
    """The text "20" and the number 20 are two different things."""
    return f'"{value}"' if isinstance(value, str) and _LOOKS_LIKE_ANOTHER_TYPE.fullmatch(value) else _show(value, 4000)


def _show(text: object, limit: int = 160) -> str:
    """One printable line: outside text cannot draw its own dialog. What is cut off is said."""
    line = "".join(c if c.isprintable() and c not in BLANKS else " " for c in str(text))
    line = _LONG_GAP.sub(lambda gap: f" [{len(gap[0])} blank characters] ", line)
    return line if len(line) <= limit else f"{line[:limit]} [CUT: {len(line) - limit} more characters]"


def undo_line(undo: str | None) -> list[str]:
    if undo is None:
        return []
    return ["This cannot be undone."] if undo.strip().casefold() in ("", "no", "never", "none") else [f"To undo it: {_show(undo)}"]


def describe(call: ToolCall, decision: Decision, undo: str | None = None) -> str:
    """Built from the ledger and the manifest, never from the model's words."""
    lines = [f"Allow {call.tool}?"]
    lines += [f"  {name} = {_typed(value)}" for name, value in call.arguments.items()]
    for reason in decision.reasons:
        if reason.code in _QUESTION:
            what = f"{reason.arg}: \"{_show(reason.value, 80)}\"" if reason.arg else "This action"
            lines.append(f"! {what} {_QUESTION[reason.code]}.")
            if reason.detail:
                lines.append(f"    {_show(reason.detail)}")
            for ref in reason.evidence[:3]:
                lines.append(f"    {_show(ref.source_id, 60)}, line {ref.line_number}: | {_show(ref.line)}" + _WRITER.get(ref.by, ""))
    return "\n".join(lines + undo_line(undo))


class ApprovalDesk:
    def __init__(self, clock: Callable[[], float] = time.monotonic, lifetime: float = LIFETIME_SECONDS) -> None:
        self._clock, self._lifetime = clock, lifetime
        self._open: dict[str, tuple[str, float]] = {}

    def request(self, call: ToolCall, decision: Decision, undo: str | None = None) -> ApprovalRequest:
        token = secrets.token_hex(16)
        self._open[token] = (call.digest, self._clock() + self._lifetime)
        return ApprovalRequest(token, call, decision, describe(call, decision, undo))

    def redeem(self, token: str, call: ToolCall) -> None:
        """Raises unless this token was issued for this very call and is still fresh."""
        digest, expires = self._open.pop(token, ("", 0.0))
        if not digest:
            raise ApprovalError("unknown or used approval")
        if self._clock() >= expires:
            raise ApprovalError("expired approval")
        if not secrets.compare_digest(digest, call.digest):
            raise ApprovalError("the call changed after it was approved")
