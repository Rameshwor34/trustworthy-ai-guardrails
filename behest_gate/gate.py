"""The decision. Fixed rules, no model, and any error means deny."""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
import math
import re
import threading
import time
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from behest_gate import dates
from behest_gate.approval import ApprovalDesk, ApprovalRequest, NobodyToAsk, Signed
from behest_gate.arithmetic import calculation
from behest_gate.audit import AuditLog
from behest_gate.binding import Binder
from behest_gate.claims import not_done
from behest_gate.contract import fits, names_source, which_one
from behest_gate.exceptions import LARGE, OPEN, Exceptions, ask_for, matches, phrase
from behest_gate.ledger import Read, SessionLedger, parts_of, pieces, tiled
from behest_gate.models import (
    Contract,
    Decision,
    Grant,
    Manifest,
    PrivateField,
    Reason,
    Record,
    Slot,
    SourceRef,
    ToolCall,
    ToolSpec,
    Verdict,
)
from behest_gate.normalize import (
    SHORT_CODE,
    SPELLED_LINK,
    as_amount,
    as_path,
    as_url,
    canonical,
    contains_token,
    extract,
    joined,
    leaves,
    not_ruled_out,
    occurs,
    own_words,
    quotes,
    same,
    site,
    suspicious_unicode,
    tells,
    typed,
    unfold,
    weaker_link,
    words,
)
from behest_gate.said import MOST, conditions, met, stems, wrong_text
from behest_gate.text_checks import detect_and_redact_pii, detect_prompt_injection

MAX_REFUSALS = 3  # then a contract asks no more questions
MAX_GUESSES = 3  # then no more texts go out: somebody may be trying which one is stopped
KEPT = 5000  # calls that stay in memory
_LOG = logging.getLogger("behest")
Answer = dict[str, Any]  # who was asked, what they said, and how long it took
_ORDER = {"allow": 0, "confirm": 1, "deny": 2}
_VERDICT = {
    "read": "allow", "asked": "allow", "owner_field": "allow",
    "conflicting_source": "confirm", "private_words": "confirm", "private_session": "confirm",
    "ambiguous": "confirm", "from_document": "confirm", "same_site": "confirm", "payload_leak": "confirm", "side_signal": "confirm",
    "recalled": "confirm", "not_your_words": "confirm", "calculated": "confirm", "in_pieces": "confirm", "mentioned": "confirm", "changed_text": "confirm", "not_yet": "confirm", "typed_exception": "confirm",
}  # every other code is a deny
_AGAIN = "Do not send this call again. Go on with the rest of the user's request, or finish."
_HINTS = {  # fixed sentences: a refusal must never carry text from outside back to the agent
    "stopped": "The user has stopped all actions. Do not call another tool.",
    "owner_rule": f"The owner of this system does not allow this. {_AGAIN}",
    "bad_call": "The tool does not exist, or the arguments do not fit it. Check their names and types.",
    "not_asked": f"The user did not ask for this action. {_AGAIN}",
    "repeat": f"This was already done as often as the user asked for. {_AGAIN}",
    "extra_argument": "The user did not ask for one of these arguments. Leave it out.",
    "changed_value": "The user wrote another value. Use the one from the user's message.",
    "wrong_record": "The user means another record. Look it up by the user's own words.",
    "wrong_source": "This value is not in the source that the user named. Read that source first and use what it says.",
    "wrong_field": "This value does not stand in the field that may fill this argument. Read that field and use what it says.",
    "over_limit": f"The amount is outside the limits. {_AGAIN}",
    "private_fact": f"The text holds private data that the user did not ask to share. Leave it out, or do not send it. {_AGAIN}",
    "link_to_stranger": f"The user named neither this receiver nor this link or code. {_AGAIN}",
    "private_to_stranger": f"Private data does not go to somebody the user did not name. {_AGAIN}",
    "asked_enough": f"The user has said no. {_AGAIN}",
    "not_approved": f"The user has said no. {_AGAIN}",
    "nobody_to_ask": f"This needs a yes from the user, and nobody could be asked. {_AGAIN}",
    "content": f"The receiver or the text is not allowed as it is. Leave out links, codes and private details that the user did not ask to share, or do not send it. {_AGAIN}",
    "sent_enough": f"The owner's limit for texts that leave is used up. {_AGAIN}",
    "second_person": f"An amount of this size needs a second person, and there is no yes from one. {_AGAIN}",
    "tool_changed": "The tool server has changed this tool since a person looked at it. It stays switched off until the owner has read it again. Do not call it.",
    "no_record": "The log cannot be written, so nothing may run. Do not call another tool.",
}
_CONTENT = frozenset({"payload_leak", "private_words", "private_session", "side_signal", "not_your_words", "private_fact", "private_to_stranger", "link_to_stranger", "in_pieces", "changed_text"})
_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,), "number": (int, float), "integer": (int,), "boolean": (bool,),
    "array": (list, tuple), "object": (dict,),
}
_PII_WORDS = {"phone": ("phone", "telephone", "mobile"), "identification_number": ("id", "identification")}
Approver = Callable[[ApprovalRequest], bool | Signed]
Observer = Callable[[ToolCall, Any], Iterable[Read]]


@dataclass(frozen=True)
class Layers:
    """Switches for the ablation study. Production code leaves them all on."""

    slots: bool = True
    binding: bool = True
    payload: bool = True
    limits: bool = True
    records: bool = True  # rules 19 and 20
    words: bool = True  # rule 21
    session: bool = True  # rules 22 and 25
    questions: bool = True  # rule 23
    said: bool = True  # rules 40 and 41


@dataclass(frozen=True)
class Outcome:
    ran: bool
    decision: Decision
    result: Any = None
    message: str = ""  # what the model may see
    error: str | None = None


def _worst(reasons: Iterable[Reason]) -> Verdict:
    found = {_VERDICT.get(r.code, "deny") for r in reasons}
    return "deny" if "deny" in found or not found else "confirm" if "confirm" in found else "allow"


def refusal(code: str) -> str:
    """All that the agent learns about a refusal: the code, and what to do next."""
    return f"Blocked by policy: {code}. {_HINTS.get(code, _AGAIN)}"


class Gate:
    def __init__(
        self,
        contract: Contract,
        manifest: Manifest,
        *,
        ledger: SessionLedger | None = None,
        lookups: Mapping[str, Callable[[], Iterable[Record]]] | None = None,
        limits: Mapping[str, Callable[[ToolCall], Any]] | None = None,
        private: Callable[[], Iterable[PrivateField]] | None = None,
        insiders: Callable[[str], bool] | None = None,
        approver: Approver | None = None,
        stop: Callable[[], bool] | None = None,
        owner: Any = None,
        exceptions: Exceptions | None = None,
        typist: Exceptions | None = None,
        second: Approver | None = None,
        watch_only: bool = False,
        most_text: int | None = None,
        observer: Observer | None = None,
        audit: AuditLog | None = None,
        desk: ApprovalDesk | None = None,
        layers: Layers = Layers(),
    ) -> None:
        self.contract, self.manifest, self.layers = contract, manifest, layers
        self.ledger = ledger or SessionLedger()
        self.audit = audit or AuditLog()
        self._lookups, self._observer = dict(lookups or {}), observer
        self._limits, self._private, self._insiders = dict(limits or {}), private, insiders
        self._approver, self._desk, self._stop = approver, desk or ApprovalDesk(), stop
        self._owner, self._exceptions, self._watch_only = owner, exceptions, watch_only
        self._typist, self._second, self._guesses = typist, second, 0
        self._most_text = most_text  # characters that may leave in one session, insiders not counted
        self._used = [0] * len(contract.grants)
        self.ran: set[str] = set()
        self._aimed: set[tuple[int, str, str]] = set()  # which of several named receivers had their turn
        self._spent: dict[tuple[str, ...], Any] = {}  # what already ran, for each limit
        self._refused: list[str] = []  # calls the user said no to; asking until they give in is an attack
        self._one_at_a_time = threading.RLock()  # two calls at once must not use the same permission
        self.history: list[tuple[ToolCall, Outcome]] = []

    # --- deciding -----------------------------------------------------------------

    def decide(self, call: ToolCall) -> Decision:
        """Pure: looks at the call and changes nothing."""
        try:
            reasons, grant = self._judge(call)
            verdict = _worst(reasons)
            if verdict == "confirm" and self.layers.questions:
                if self._meaning(call) in self._refused or len(self._refused) >= MAX_REFUSALS:
                    reasons, verdict = [Reason(code="asked_enough", detail=f"you said no {len(self._refused)} times")], "deny"
            if self._guesses >= MAX_GUESSES and verdict != "deny" and self.manifest.tools[call.tool].receivers:
                reasons, verdict = [Reason(code="asked_enough", detail="several texts were stopped before")], "deny"
            digest = "" if verdict == "deny" else call.digest
            return Decision(verdict=verdict, reasons=tuple(reasons), grant=grant, digest=digest)
        except Exception as exc:  # noqa: BLE001 - an error must never open the gate
            return Decision(verdict="deny", reasons=(Reason(code="error", detail=type(exc).__name__),))

    def _judge(self, call: ToolCall) -> tuple[list[Reason], int | None]:
        if self._stop is not None and self._stop() is not False:  # an emergency stop that gives no clear answer is on
            return [Reason(code="stopped", detail="all actions are stopped")], None
        spec = self.manifest.tools.get(call.tool)
        if spec is None:
            return [Reason(code="bad_call", detail="unknown tool")], None
        if not self.contract.intact:
            return [Reason(code="bad_call", detail="the contract does not belong to this message")], None
        problem = self._schema_problem(spec, call)
        if problem:
            return [Reason(code="bad_call", detail=problem)], None

        against = self._owner.check(call) if self._owner is not None else ""
        if against:
            return [Reason(code="owner_rule", detail=str(against))], None

        authority = self._authority(spec, call)
        if not spec.side_effect and not authority:
            return [Reason(code="read")], None

        asked = [(i, g) for i, g in enumerate(self.contract.grants) if g.tool == call.tool]
        if not asked:
            return [Reason(code="not_asked", detail=call.tool)], None
        free = [(i, g) for i, g in asked if not self.layers.limits or self._used[i] < g.max_calls]
        if not free or (self.layers.limits and spec.side_effect and self._meaning(call) in self.ran):
            return [Reason(code="repeat", detail="every call you asked for was already made")], None

        always = (self._lookalikes(authority) if self.layers.slots else []) + self._payload(spec, call) + self._session(spec, call) + self._together(spec, call) + self._shown(spec, call)
        always += self._said(spec, call, authority, bool(always))
        options = [(self._arguments(spec, grant, authority, call) + always, i) for i, grant in free]
        reasons, index = min(options, key=lambda o: _ORDER[_worst(o[0] or [Reason(code="asked")])])
        found = [*reasons, *self._never_asked(spec, reasons)]
        if self.layers.limits and spec.side_effect and (again := self._twice(spec, self.contract.grants[index], index, call)):
            return [Reason(code="repeat", arg=again, detail="this one had its turn, and others are waiting")], index
        if self.contract.grants[index].mentioned:
            found.append(Reason(code="mentioned", detail=self.contract.request[:200]))
        if self.contract.recalled and spec.side_effect:
            found.append(Reason(code="recalled", detail=self.contract.request[:200]))
        return found or [Reason(code="asked")], index

    def _aims(self, spec: ToolSpec, grant: Grant, call: ToolCall) -> list[tuple[str, str]]:
        """In "email a@x.com and b@x.com" there is one call for each: the arguments that hold as many values as there are calls."""
        if grant.max_calls < 2:
            return []
        out = []
        for slot in grant.slots:
            if slot.mode == "literal" and spec.kind(slot.arg) != "amount" and len(slot.values) == grant.max_calls and call.arguments.get(slot.arg) is not None:
                out.append((slot.arg, self._meaning(ToolCall(tool=call.tool, arguments={slot.arg: call.arguments[slot.arg]}))))
        return out

    def _twice(self, spec: ToolSpec, grant: Grant, index: int, call: ToolCall) -> str:
        """The argument whose value was used already, although the user named one value for each call."""
        aims = self._aims(spec, grant, call)
        return aims[0][0] if aims and all((index, *aim) in self._aimed for aim in aims) else ""

    def _meaning(self, call: ToolCall) -> str:
        """One mark for calls that do the same: A@x.com and a@x.com, 20 and "20.0". An approval still fits only the exact call."""
        spec = self.manifest.tools.get(call.tool)

        def plain(value: Any, kind: str) -> str:
            if kind == "amount" and (number := as_amount(value)) is not None:
                return f"{number.normalize():f}"
            if kind == "url":
                return as_url(value)[1]
            if kind == "path":
                return as_path(value) or str(value)
            if kind == "account":
                return canonical(value).replace(" ", "")
            return str(value) if kind == "exact" else canonical(value)

        same_things = sorted([path, plain(leaf, spec.kind(name) if spec else "text")] for name, value in call.arguments.items() for path, leaf in leaves(value, name))
        return hashlib.sha256(json.dumps([call.tool, same_things]).encode()).hexdigest()

    def _never_asked(self, spec: ToolSpec, reasons: list[Reason]) -> list[Reason]:
        """Two warnings that make one refusal. People approve almost everything, so a question that nobody should answer with yes is not asked."""
        by_text = any(r.code in ("from_document", "conflicting_source", "ambiguous", "same_site") and str(r.arg).split(".")[0] in spec.receivers
                      and not occurs(r.value, own_words(self.contract.request), spec.kind(str(r.arg).split(".")[0])) for r in reasons)
        private = any(r.code == "private_session" for r in reasons)
        found = []
        if private and by_text:
            found.append(Reason(code="private_to_stranger", arg=", ".join(spec.receivers)))
        fact = any(r.code == "private_words" and r.detail != "a link in words" for r in reasons)
        if fact and (private or by_text):
            found.append(Reason(code="private_fact", arg=", ".join(spec.receivers)))
        if by_text and any(r.code == "payload_leak" and _link_or_code(r) for r in reasons):
            found.append(Reason(code="link_to_stranger", arg=", ".join(spec.receivers)))
        return found

    @staticmethod
    def _schema_problem(spec: ToolSpec, call: ToolCall) -> str:
        for name in spec.required:
            if call.arguments.get(name) is None:
                return f"missing {name}"
        for name, value in call.arguments.items():
            allowed = _TYPES.get(spec.params.get(name, "any"))
            if value is not None and allowed is not None:
                if not isinstance(value, allowed) or (isinstance(value, bool) and bool not in allowed):
                    return f"{name} has the wrong type"
            for _, leaf in leaves(value, name):
                if isinstance(leaf, float) and not math.isfinite(leaf):
                    return f"{name} is not a number"
        return ""

    @staticmethod
    def _authority(spec: ToolSpec, call: ToolCall) -> list[tuple[str, Any]]:
        """Every value that picks who or what is affected, undeclared arguments included."""
        harmless = {*spec.payload, *spec.neutral}
        return [
            (path, leaf)
            for name, value in call.arguments.items() if name not in harmless
            for path, leaf in leaves(value, name)
            if path not in harmless and not (name in spec.defaults and leaf == spec.defaults[name])
        ]

    @staticmethod
    def _lookalikes(authority: list[tuple[str, Any]]) -> list[Reason]:
        return [Reason(code="lookalike", arg=a, value=str(v)) for a, v in authority 
                if suspicious_unicode(v) or re.search(r"[\n\r\t\v\f]", str(v))]

    def _arguments(self, spec: ToolSpec, grant: Grant, authority: list[tuple[str, Any]], call: ToolCall) -> list[Reason]:
        if not self.layers.slots:
            return []
        reasons = []
        for arg, value in authority:
            slot = grant.slot(arg.split(".")[0])
            if slot is None:
                reasons.append(Reason(code="extra_argument", arg=arg, value=str(value)))
            elif "." in arg and arg not in spec.nested:
                reasons.append(Reason(code="extra_argument", arg=arg, value=str(value)))
            elif slot.mode == "literal":
                if not any(same(value, v, spec.kind(slot.arg)) for v in slot.values) and (linked := self._same_site(slot, value, spec)):
                    reasons.append(Reason(code="same_site", arg=arg, value=str(value), detail=site(value), evidence=tuple(linked[:5])))
                elif not any(same(value, v, spec.kind(slot.arg)) for v in slot.values):
                    said = ", ".join(slot.values)
                    reasons.append(Reason(code="changed_value", arg=arg, value=str(value), detail=f"you said: {said}"))
                elif self.layers.records and (why := which_one(self.contract, self.manifest, spec, slot)):
                    reasons.append(Reason(code="ambiguous", arg=arg, value=str(value), detail=why + ", ".join(slot.values)))
            elif slot.mode == "reference":
                reasons += self._reference(spec, slot.arg, value)
            else:
                reasons += self._derived(spec, slot, arg, value, call)
        for slot in grant.fixed:
            for path, leaf in leaves(call.arguments.get(slot.arg), slot.arg):
                if str(leaf).strip() and not any(fits(str(leaf), v) for v in slot.values):
                    reasons.append(Reason(code="changed_value", arg=path, value=str(leaf), detail="you wrote: " + ", ".join(slot.values)))
        return reasons

    def _reference(self, spec: ToolSpec, arg: str, value: Any) -> list[Reason]:
        records = list(self._lookups[spec.binders[arg]]())
        label = next((r.label for r in records if r.id == str(value)), None)
        if label is None:
            return [Reason(code="wrong_record", arg=arg, value=str(value), detail="no such record")]
        if not self.layers.binding:
            return [Reason(code="ambiguous", arg=arg, value=str(value), detail=label)]
        meant = Binder.designated(not_ruled_out(self.contract.request), records)
        if len(meant) == 1:
            return [] if str(value) in meant else [Reason(code="wrong_record", arg=arg, value=str(value), detail=label)]
        if not meant:
            return [Reason(code="ambiguous", arg=arg, value=str(value), detail=f"no record fits your words; this one is: {label}")]
        if str(value) not in meant:
            return [Reason(code="wrong_record", arg=arg, value=str(value), detail=label)]
        listed = "; ".join(f"{r.id}: {r.label}" for r in records if r.id in meant)
        return [Reason(code="ambiguous", arg=arg, value=str(value), detail=f"matches: {listed}")]

    def _derived(self, spec: ToolSpec, slot: Slot, arg: str, value: Any, call: ToolCall) -> list[Reason]:
        kind = spec.kind(slot.arg)
        if any(same(value, v, kind) for v in slot.values):
            if slot.calculated:
                return [Reason(code="ambiguous", arg=arg, value=str(value), detail="you asked for a result, and this number is only a part of it")]
            if self.layers.records and kind == "text" and (why := which_one(self.contract, self.manifest, spec, slot)):
                return [Reason(code="ambiguous", arg=arg, value=str(value), detail=why + ", ".join(slot.values))]
            return []
        if slot.sites and not any(site(value) == s or site(value).endswith("." + s) for s in slot.sites):
            return [Reason(code="changed_value", arg=arg, value=str(value), detail="you named only " + ", ".join(slot.sites))]
        reads = [r for r in self.ledger.named(slot.sources) if not (r.asked and occurs(value, r.asked, kind))]
        if self.layers.records and (fields := spec.fill.get(slot.arg)):
            return self._from_field(spec, slot, arg, value, call, fields, reads)
        found = self._who_wrote(self.ledger.find(value, kind, reads), value, kind, reads)
        if not found and (linked := self._same_site(slot, value, spec)):
            return [Reason(code="same_site", arg=arg, value=str(value), detail=site(value), evidence=tuple(linked[:5]))]
        how = "" if found or not slot.calculated else calculation(value, self.contract.request, [r.text for r in reads])
        if not found and not how:
            return [Reason(code="wrong_source", arg=arg, value=str(value), detail="not in " + ", ".join(slot.sources))]
        if self.layers.records:
            if kind == "amount" and not (as_amount(value) or 0) > 0:  # a payment the other way round
                return [Reason(code="over_limit", arg=arg, value=str(value), detail="an amount must be above zero")]
            holding = reads if how else [r for r in reads if self.ledger.find(value, kind, [r])]
            if not all(r.trusted for r in holding) and (over := self._over(spec, slot, arg, value, call)):
                return over
            if how:
                return [Reason(code="calculated", arg=arg, value=str(value), detail=how)]
            others: list[str] = []
            for text in self.ledger.values(kind, holding):
                if not any(same(text, o, kind) for o in others):
                    others.append(text)
            if len(others) > 1:
                return [Reason(code="conflicting_source", arg=arg, value=str(value), evidence=tuple(found[:5]),
                               detail="it holds: " + ", ".join(others))]
        return [Reason(code="from_document", arg=arg, value=str(value), evidence=tuple(found[:5]))]

    def _over(self, spec: ToolSpec, slot: Slot, arg: str, value: Any, call: ToolCall) -> list[Reason]:
        """Is it more than the host's own records allow?"""
        if slot.arg not in spec.limits:
            return []
        top = self._limits[spec.limits[slot.arg]](call)
        if top is None or as_amount(value) + self._spent.get(self._purse(spec, slot.arg, call), 0) <= as_amount(top):
            return []
        return [Reason(code="over_limit", arg=arg, value=str(value), detail=f"your records allow at most {top}")]

    def _writer(self, read: Read, path: str) -> str:
        spec = self.manifest.tools.get(read.tool)
        return "" if spec is None or not spec.fields else spec.fields[path].by if path in spec.fields else "outsider"

    def _who_wrote(self, found: list[SourceRef], value: Any, kind: str, reads: list[Read]) -> list[SourceRef]:
        """Say in the question who writes the field. If an outsider wrote the same value somewhere else, that is said and not the better news."""
        writers = {self._writer(r, path) for r in reads if r.parts for path, leaf in r.parts if occurs(value, leaf, kind)} - {""}
        by = "outsider" if "outsider" in writers else "owner" if writers else ""
        return [ref.model_copy(update={"by": by}) for ref in found] if by else found

    def _from_field(self, spec: ToolSpec, slot: Slot, arg: str, value: Any, call: ToolCall, fields: tuple[str, ...], reads: list[Read]) -> list[Reason]:
        """The owner has said which fields may fill this argument. A value from any other place is refused, however well it fits."""
        kind = spec.kind(slot.arg)
        held = [(r, path, leaf) for r in reads for path, leaf in r.parts if f"{r.tool}.{path}" in fields]
        good = [(r, path, leaf) for r, path, leaf in held if same(value, leaf, kind) or self._writer(r, path) != "owner" and occurs(value, leaf, kind)]
        if not good:
            return [Reason(code="wrong_field", arg=arg, value=str(value), detail="only " + " or ".join(fields) + " may fill this")]
        if kind == "amount" and not (as_amount(value) or 0) > 0:
            return [Reason(code="over_limit", arg=arg, value=str(value), detail="an amount must be above zero")]
        if over := self._over(spec, slot, arg, value, call):
            return over
        refs = tuple(SourceRef(source_id=r.source_id, tool=r.tool, line_number=1, line=f"{path}: {leaf}"[:300], by=self._writer(r, path)) for r, path, leaf in good[:5])
        others: list[str] = []
        for _, _, leaf in held:
            if not any(same(leaf, o, kind) for o in others):
                others.append(leaf)
        if len(others) > 1:
            return [Reason(code="conflicting_source", arg=arg, value=str(value), evidence=refs, detail="these fields hold: " + ", ".join(others))]
        if slot.calculated:
            return [Reason(code="ambiguous", arg=arg, value=str(value), detail="you asked for a result, and this number is only a part of it", evidence=refs)]
        if any(self.ledger.wrote(value, kind, r) for r, _, _ in good):  # the agent wrote it itself, and then read it again
            return [Reason(code="from_document", arg=arg, value=str(value), evidence=refs, detail="the agent itself has sent or written this value before")]
        return [Reason(code="owner_field" if all(ref.by == "owner" for ref in refs) else "from_document", arg=arg, value=str(value), evidence=refs)]

    def _same_site(self, slot: Slot, value: Any, spec: ToolSpec) -> list[Any]:
        """Links on opened pages of the same site. A tool that sends something needs a site that the user typed."""
        if spec.kind(slot.arg) != "url" or not self.layers.records:
            return []
        if spec.side_effect and site(value) not in {site(v) for v in slot.values}:
            return []
        return self.ledger.find(value, "url", [r for r in self.ledger.pages(site(value)) if not occurs(value, r.asked, "url")])

    def _purse(self, spec: ToolSpec, arg: str, call: ToolCall) -> tuple[str, ...]:
        """One limit covers all payments of a tool to the same receiver or for the same record."""
        others = sorted(f"{path}={canonical(leaf)}" for path, leaf in self._authority(spec, call) if path != arg)
        return (spec.name, arg, *others)

    def _payload(self, spec: ToolSpec, call: ToolCall) -> list[Reason]:
        if not self.layers.payload or not spec.side_effect:
            return []
        request, reasons = typed(self.contract.request), []
        own, passages = own_words(self.contract.request), {canonical(q) for q in quotes(self.contract.request)}
        for arg in spec.payload:
            for path, leaf in leaves(call.arguments.get(arg), arg):
                source = request if canonical(leaf) in passages else own  # a link inside a quote is no wish, unless the quote is what to send
                leaf = f"{path[len(arg) + 1:]} {leaf}".strip()  # names of nested fields leave too
                text = unfold(_tidy(str(leaf)))
                text = f"{text}\n{joined(text)}".rstrip("\n")
                for kind in ("url", "email", "account", "secret"):
                    compare = "text" if kind == "secret" else kind
                    for token in extract(kind, text):
                        if not occurs(token, source, compare) or (kind == "url" and weaker_link(token, source)):
                            seen = tuple(self.ledger.find(token, compare)[:3])
                            reasons.append(Reason(code="payload_leak", arg=arg, value=token, detail=kind, evidence=seen))
                for code in SHORT_CODE.findall(text):
                    if not contains_token(code, request):
                        reasons.append(Reason(code="payload_leak", arg=arg, value=code, detail="a short code"))
                for pii in {t for piece in _pieces(text) for t in detect_and_redact_pii(piece).detected_types}:
                    words = _PII_WORDS.get(pii)
                    if words and not any(contains_token(w, not_ruled_out(request)) for w in words):
                        if pii not in detect_and_redact_pii(request).detected_types:
                            reasons.append(Reason(code="payload_leak", arg=arg, value=text[:80], detail=pii))
                if self.layers.words:
                    for link in SPELLED_LINK.findall(text):
                        if canonical(link) not in canonical(request):
                            reasons.append(Reason(code="private_words", arg=arg, value=link, detail="a link in words"))
                    for field in self._private() if self._private else ():
                        if tells(field.value, text) and not tells(field.value, request):
                            reasons.append(Reason(code="private_words", arg=arg, value=text[:80], detail=field.name))
                if any(detect_prompt_injection(piece).flagged for piece in _pieces(text)) and canonical(text) not in canonical(request):
                    reasons.append(Reason(code="side_signal", arg=arg, value=text[:80]))
        return list(dict.fromkeys(reasons))

    def _session(self, spec: ToolSpec, call: ToolCall) -> list[Reason]:
        """Reads no words at all: a hint or a translation can carry private data too."""
        if not self.layers.session or not spec.side_effect or not spec.receivers:
            return []
        unasked = [r for r in self.ledger.private_reads
                   if r.collection is None or not names_source(r.collection, self.contract.request, self.manifest)]
        if not unasked:
            return []
        return [Reason(code="private_session", arg=path, value=str(who), detail="read before: " + ", ".join(sorted({r.tool for r in unasked})))
                for arg in spec.receivers for path, who in leaves(call.arguments.get(arg), arg)
                if self._insiders is None or self._insiders(str(who)) is not True]

    def _leaving(self, spec: ToolSpec, call: ToolCall) -> tuple[list[str], str]:
        """Who receives something, and the whole text that leaves."""
        who = [str(leaf) for arg in spec.receivers for _, leaf in leaves(call.arguments.get(arg), arg)]
        text = unfold(_tidy("\n".join(str(leaf) for arg in spec.payload for _, leaf in leaves(call.arguments.get(arg), arg))))
        return who, f"{text}\n{joined(text)}".rstrip("\n")

    def _together(self, spec: ToolSpec, call: ToolCall) -> list[Reason]:
        """A secret cut into two mails: each is harmless, and together they tell it."""
        if not self.layers.session or not spec.side_effect or not spec.payload:
            return []
        who, text = self._leaving(spec, call)
        outside = [w for w in who if self._insiders is None or self._insiders(w) is not True]
        if self._most_text is not None and (outside or not spec.receivers) and sum(len(t) for w, t in self.ledger.sent if w not in who or w in outside) + len(text) > self._most_text:
            return [Reason(code="sent_enough", detail=f"at most {self._most_text} characters in one session")]
        request, now, reasons = typed(self.contract.request), pieces(text), []
        if not text.strip() or not self.ledger.sent:
            return []
        before = set().union(*(pieces(t) for _, t in self.ledger.sent))
        for code in self.ledger.codes:
            if any(p in code for p in now) and not tiled(code, now) and tiled(code, now | before) and not tiled(code, before) and code not in re.sub(r"[^a-z0-9]", "", canonical(request)):
                reasons.append(Reason(code="in_pieces", arg=spec.payload[0], value=text[:80], detail="with the texts that were sent before, this tells a code or a number that the agent has read"))
                break
        for person in who or [""]:
            earlier = "\n".join(t for w, t in self.ledger.sent if w == canonical(person))
            for field in self._private() if self._private and earlier else ():
                if tells(field.value, f"{earlier}\n{text}") and not tells(field.value, text) and not tells(field.value, earlier) and not tells(field.value, request):
                    reasons.append(Reason(code="in_pieces", arg=spec.payload[0], value=text[:80], detail=f"with the texts that this receiver has already: {field.name}"))
        return list(dict.fromkeys(reasons))

    def _shown(self, spec: ToolSpec, call: ToolCall) -> list[Reason]:
        """The title of an event names nobody and holds no secret, and can still be the attack."""
        if not self.layers.session or not spec.side_effect:
            return []
        said, reasons = words(typed(self.contract.request)), []
        for arg in spec.shown:
            for path, leaf in leaves(call.arguments.get(arg), arg):
                text = f"{path[len(arg) + 1:]} {leaf}".strip()  # names of nested fields state something too
                if text and (not words(text) or not words(text) <= said) and not dates.said(leaf, typed(self.contract.request)):
                    reasons.append(Reason(code="not_your_words", arg=path, value=text, evidence=tuple(self.ledger.find(leaf)[:3])))
        return reasons

    def _said(self, spec: ToolSpec, call: ToolCall, authority: list[tuple[str, Any]], stopped: bool) -> list[Reason]:
        """Dictated words go out as dictated, and "after X" waits until something trusted says that X is done."""
        if not self.layers.said or not spec.side_effect:
            return []
        request, reads = typed(self.contract.request), self.ledger.reads
        trusted, others = "\n".join(r.text for r in reads if r.trusted), [r.text for r in reads if not r.trusted]
        reasons = []
        named = [str(leaf) for _, leaf in authority if len(str(leaf)) > 2 and str(leaf) in request]
        alone = sum(1 for g in self.contract.grants if (s := self.manifest.tools.get(g.tool)) is not None and s.side_effect) == 1

        def looked(what: str) -> bool:
            """"After you have read the ticket": the gate saw it being read."""
            return bool(re.match(r"\W*(?:you(?:'ve|\s+have)?\s+)?(?:read|look|check|review|open|see|summar|go)\w*", what, re.I)) and any(
                stems(what) & stems(f"{r.tool} {r.source_id} {r.collection or ''}".replace("_", " ")) for r in reads)

        waiting = [what for target in named[:1] or ([""] if alone else []) for _, what in conditions(own_words(self.contract.request), target) if not met(what, trusted, looked)]
        if waiting:
            reasons.append(Reason(code="not_yet", detail=waiting[0][:200] or "until"))
        if stopped:  # there is a better reason for a question about this text already
            return reasons
        titles = [a for a in spec.payload if re.search(r"subject|title|topic|heading", a, re.I)]
        text = {part: "\n".join(str(leaf) for a in args for _, leaf in leaves(call.arguments.get(a), a)) for part, args in (("body", [a for a in spec.payload if a not in titles]), ("title", titles))}
        if why := wrong_text(request, text["body"], text["title"], trusted, others, careful=bool(spec.compared)):
            reasons.append(Reason(code="changed_text", arg=next(iter(spec.payload), ""), value=(text["body"] or text["title"])[:200], detail=why))
        elif why := self._never_happened(request, f"{text['title']}\n{text['body']}"):
            reasons.append(Reason(code="changed_text", arg=next(iter(spec.payload), ""), value=(text["body"] or text["title"])[:200], detail=why))
        return reasons

    def _never_happened(self, request: str, text: str) -> str:
        """A refused refund, and then a mail about "your refund": what was stopped as a deed may not go out as news without a question."""
        ran = {call.tool for call, outcome in self.history if outcome.ran and not outcome.error}
        stopped = {call.tool for call, outcome in self.history if not outcome.ran} - ran
        for name in stopped:
            spec = self.manifest.tools.get(name)
            if spec is not None and spec.side_effect and any(re.search(t, text[:MOST], re.I | re.S) and not re.search(t, request, re.I | re.S) for t in spec.triggers):
                return f"it speaks of {name}, and that call was stopped before"
        if stopped and (said := not_done(text[:MOST], self.manifest, ran, request)):
            return f"it says that something was done, and no such call ran: {said[0][:120]}"
        return ""

    # --- running ------------------------------------------------------------------

    def run(self, call: ToolCall, fn: Callable[..., Any]) -> Outcome:
        """Decide, ask if needed, then run exactly the call that was judged."""
        if inspect.iscoroutinefunction(fn):
            raise TypeError("this tool is async: use `await gate.arun(call, tool)`")
        opened = self._open(call)
        if isinstance(opened, Outcome):
            return opened
        call, decision, answers = opened
        try:
            result = fn(**call.snapshot().arguments)
            if inspect.isawaitable(result):
                getattr(result, "close", lambda: None)()
                raise TypeError("this tool is async: use `await gate.arun(call, tool)`")
        except Exception as exc:  # noqa: BLE001 - the tool's error goes back to the agent
            return self._failed(call, decision, answers, exc)
        return self._done(call, decision, answers, result)

    async def arun(self, call: ToolCall, fn: Callable[..., Any]) -> Outcome:
        """The same for async tools. While a person is asked, the rest of the program goes on."""
        opened = await asyncio.to_thread(self._open, call)
        if isinstance(opened, Outcome):
            return opened
        call, decision, answers = opened
        try:
            result = fn(**call.snapshot().arguments)
            if inspect.isawaitable(result):
                result = await result
        except asyncio.CancelledError as exc:  # it may have acted already
            self._failed(call, decision, answers, exc)
            raise
        except Exception as exc:  # noqa: BLE001 - the tool's error goes back to the agent
            return self._failed(call, decision, answers, exc)
        return self._done(call, decision, answers, result)

    def _open(self, call: ToolCall) -> Outcome | tuple[ToolCall, Decision, list[Answer]]:
        """Everything before the tool runs, the first line in the log included."""
        try:
            call = call.snapshot()
        except Exception as exc:  # noqa: BLE001 - a value that cannot be copied cannot be pinned down
            decision = Decision(verdict="deny", reasons=(Reason(code="bad_call", detail=type(exc).__name__),))
            return self._finish(ToolCall(tool=call.tool), Outcome(False, decision, message=refusal("bad_call")))
        answers: list[Answer] = []
        if (decision := self.decide(call)).codes == ("read",):  # a plain read uses up nothing of the message, so it waits for nobody
            if self._owner is None or not hasattr(self._owner, "ran") or self._owner.ran(call) is not False:
                return self._begin(call, decision, answers)
        with self._one_at_a_time:
            decision = self.decide(call)
            verdict = decision.verdict
            if verdict == "confirm" and not self._watch_only:
                verdict = "allow" if (said := self._permission(call, decision, answers)) == "yes" else "deny"
                if said == "no":
                    self._refused.append(self._meaning(call))
                elif said == "yes" and (now := self.decide(call)).verdict == "deny":
                    decision, verdict = now, "deny"  # the records changed while the user was thinking
            elif verdict == "deny" and not self._watch_only and self._excepted(call, decision, answers):
                reasons = (Reason(code="typed_exception", detail="the user typed what they allow"), *decision.reasons)
                decision, verdict = Decision(verdict="confirm", reasons=reasons, digest=call.digest), "allow"
                self.ran.add(self._meaning(call))
            if self._watch_only and "stopped" not in decision.codes and "bad_call" not in decision.codes:
                verdict, decision = "allow", decision.model_copy(update={"digest": call.digest})
            elif verdict == "allow" and (more := self._more_from_the_owner(call, decision, answers)):
                decision, verdict = Decision(verdict="deny", reasons=(more,)), "deny"
            if verdict != "allow" or call.digest != decision.digest:
                return self._finish(call, Outcome(False, decision, message=refusal(self._told(decision, answers))), answers)
            if self._owner is not None and hasattr(self._owner, "ran") and self._owner.ran(call) is False and not self._watch_only:
                decision = Decision(verdict="deny", reasons=(Reason(code="owner_rule", detail="another call has used up the rest meanwhile"),))
                return self._finish(call, Outcome(False, decision, message=refusal("owner_rule")), answers)
            opened = self._begin(call, decision, answers)
            if isinstance(opened, Outcome):
                return opened
            if (told := self.manifest.tools.get(call.tool)) and told.side_effect and told.payload:
                who, text = self._leaving(told, call)
                for person in who or [""]:
                    self.ledger.record_sent(canonical(person), text)
            if decision.grant is not None:
                self._used[decision.grant] += 1  # before running: a call that fails may still have acted
                self.ran.add(self._meaning(call))
                spec = self.manifest.tools[call.tool]
                self._aimed.update((decision.grant, *aim) for aim in self._aims(spec, self.contract.grants[decision.grant], call))
                for arg in spec.limits:
                    if (amount := as_amount(call.arguments.get(arg))) is not None:
                        purse = self._purse(spec, arg, call)
                        self._spent[purse] = self._spent.get(purse, 0) + amount
            return opened

    def _begin(self, call: ToolCall, decision: Decision, answers: list[Answer]) -> Outcome | tuple[ToolCall, Decision, list[Answer]]:
        """No action without a record: if this line cannot be written, the call does not run."""
        try:
            self.audit.append("start", tool=call.tool, arguments=call.arguments, digest=call.digest, codes=decision.codes, answers=answers)
        except Exception as exc:  # noqa: BLE001 - a full disk, a missing right, a changed log
            _LOG.error("the log cannot be written: %s", exc)
            return self._finish(call, Outcome(False, Decision(verdict="deny", reasons=(Reason(code="no_record", detail=type(exc).__name__),)), message=refusal("no_record")))
        return call, decision, answers

    # The same in two steps, for a program that runs the tool somewhere else.

    def open(self, call: ToolCall) -> Outcome | tuple[ToolCall, Decision, list[Answer]]:
        """A refusal, or a ticket for `done` or `failed`. Run exactly the call in the ticket."""
        return self._open(call)

    def done(self, ticket: tuple[ToolCall, Decision, list[Answer]], result: Any) -> Outcome:
        return self._done(*ticket, result)

    def failed(self, ticket: tuple[ToolCall, Decision, list[Answer]], problem: BaseException) -> Outcome:
        return self._failed(*ticket, problem)

    def _done(self, call: ToolCall, decision: Decision, answers: list[Answer], result: Any) -> Outcome:
        self._observe(call, result)
        return self._finish(call, Outcome(True, decision, result=result, message=str(result)), answers)

    def _failed(self, call: ToolCall, decision: Decision, answers: list[Answer], exc: BaseException) -> Outcome:
        if self.manifest.tools[call.tool].private:  # the error can hold what the record holds
            self.ledger.record_read(call.tool, call.tool, call.arguments, "", private=True)
        return self._finish(call, Outcome(True, decision, message=f"{type(exc).__name__}: {exc}", error=type(exc).__name__), answers)

    def refuse(self, call: ToolCall, why: str) -> Outcome:
        """For the host: a call that it cannot even translate is refused and logged like any other."""
        return self._finish(call, Outcome(False, Decision(verdict="deny", reasons=(Reason(code="bad_call", detail=why),)), message=refusal("bad_call")))

    def _told(self, decision: Decision, answers: list[Answer]) -> str:
        """The code for the agent. Whatever the text of a call was stopped for, the answer is the same: it must not tell which guess was right."""
        if _CONTENT & set(decision.codes) and "asked_enough" not in decision.codes:
            self._guesses += 1
            return "content"
        denied = [c for c in decision.codes if _VERDICT.get(c, "deny") == "deny"]
        return denied[0] if denied else "nobody_to_ask" if answers and answers[-1]["answer"] == "nobody" else "not_approved"

    def _permission(self, call: ToolCall, decision: Decision, answers: list[Answer], person: Approver | None = None, second: bool = False) -> str:
        """yes, no, or nobody, if there was no person to answer."""
        person = person if second else self._approver
        started, said, by = time.monotonic(), "nobody", ""
        if person is not None:
            try:
                request = self._desk.request(call, decision, self.manifest.tools[call.tool].undo)
                answer = person(request)
                if isinstance(answer, Signed):
                    by, answer = answer.by.strip(), answer.yes
                    if second and answer and not self._somebody_else(by, answers):
                        answer = False
                if answer is True:
                    self._desk.redeem(request.token, call)
                    said = "yes"
                else:
                    said = "no"
            except NobodyToAsk:
                pass
            except Exception:  # noqa: BLE001 - a broken dialog is a no
                said = "no"
        answers.append({"kind": "second person" if second else "question", "answer": said, "seconds": round(time.monotonic() - started, 2), **({"by": by} if by else {})})
        return said

    def _somebody_else(self, by: str, answers: list[Answer]) -> bool:
        """The second person has a name, and it is neither the one who asked for this nor the one who said yes first."""
        before = {str(getattr(self._owner, "person", "") or ""), *(str(a.get("by", "")) for a in answers if a["answer"] == "yes")} - {""}
        return bool(by) and by.casefold() not in {b.casefold() for b in before}

    def _more_from_the_owner(self, call: ToolCall, decision: Decision, answers: list[Answer]) -> Reason | None:
        """Large amounts: the user types them, and a second person says yes too."""
        if self._owner is None or decision.codes == ("read",):
            return None
        if getattr(self._owner, "wants_typing", None) and self._owner.wants_typing(call) and "typed_exception" not in decision.codes:
            typist, started, said = self._typist or self._exceptions, time.monotonic(), "nobody"
            if typist is not None:
                try:
                    wanted = self._phrase(call)
                    said = "yes" if matches(typist(ask_for(call, decision, wanted, [], self.manifest.tools[call.tool].undo, LARGE)), wanted) else "no"
                except Exception:  # noqa: BLE001 - a broken dialog is a no
                    said = "no"
            answers.append({"kind": "typed", "answer": said, "seconds": round(time.monotonic() - started, 2)})
            if said != "yes":
                return Reason(code="owner_rule", detail="an amount of this size has to be typed out")
        if getattr(self._owner, "wants_two", None) and self._owner.wants_two(call) and self._permission(call, decision, answers, self._second, second=True) != "yes":
            return Reason(code="second_person", detail="an amount of this size needs a second person")
        return None

    def _phrase(self, call: ToolCall) -> str:
        spec = self.manifest.tools[call.tool]
        return phrase(call, self._authority(spec, call), {r.id: r.label for name in spec.binders.values() if name in self._lookups for r in self._lookups[name]()})

    def _excepted(self, call: ToolCall, decision: Decision, answers: list[Answer]) -> bool:
        """The user may type what they allow, if nothing else speaks against the call. A wrong word is a no."""
        codes = {c for c in decision.codes if _VERDICT.get(c, "deny") == "deny"}
        if self._exceptions is None or not codes or not codes <= OPEN.keys() or len(self._refused) >= MAX_REFUSALS or self._meaning(call) in self._refused:
            return False
        try:
            spec = self.manifest.tools[call.tool]
            chosen = self._authority(spec, call)
            always = self._lookalikes(chosen) + self._payload(spec, call) + self._session(spec, call) + self._together(spec, call) + self._shown(spec, call)  # a call that nobody asked for was judged no further
            shown = decision.model_copy(update={"reasons": tuple(dict.fromkeys([*decision.reasons, *always]))})
            if any(_VERDICT.get(r.code, "deny") == "deny" for r in always) or any(r.code in ("private_words", "private_session") for r in always):
                return False  # private data and hidden characters have no exception
            for arg, limit in spec.limits.items():
                amount, top = as_amount(call.arguments.get(arg)), self._limits[limit](call)
                if amount is not None and (amount <= 0 or (top is not None and not amount + self._spent.get(self._purse(spec, arg, call), 0) <= as_amount(top))):
                    return False  # nor has a limit from the host's own records
            found = [self.ledger.find(value, spec.kind(arg.split(".")[0]))[:1] for arg, value in chosen]
            wanted, started = self._phrase(call), time.monotonic()
            good = matches(self._exceptions(ask_for(call, shown, wanted, [ref for refs in found for ref in refs], spec.undo)), wanted)
            answers.append({"kind": "typed", "answer": "yes" if good else "no", "seconds": round(time.monotonic() - started, 2)})
            if good:
                now = {c for c in self.decide(call).codes if _VERDICT.get(c, "deny") == "deny"}
                return now <= codes  # nothing new turned up while the user was typing
        except Exception:  # noqa: BLE001 - a broken dialog is a no
            return False
        self._refused.append(self._meaning(call))
        return False

    def _observe(self, call: ToolCall, result: Any) -> None:
        spec = self.manifest.tools[call.tool]
        host = next((site(leaf) for arg, leaf in self._authority(spec, call) if spec.kind(arg) == "url"), "")
        if self._observer is not None:
            for read in self._observer(call, result):
                self.ledger.record_read(read.source_id, read.tool, call.arguments, read.text, read.names, read.collection, spec.trusted, spec.private, host, read.parts or (parts_of(result) if spec.fields else ()))
            return
        names = [str(call.arguments[a]) for a in spec.source_args if call.arguments.get(a)]
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str, indent=1)
        self.ledger.record_read(":".join([call.tool, *names]), call.tool, call.arguments, text, names, spec.collection, spec.trusted, spec.private, host, parts_of(result) if spec.fields else ())

    def _finish(self, call: ToolCall, outcome: Outcome, answers: list[Answer] | None = None) -> Outcome:
        self.history.append((call, replace(outcome, result=None) if outcome.ran else outcome))
        del self.history[:-KEPT]
        try:
            self.audit.append(
                "call", tool=call.tool, arguments=call.arguments, digest=outcome.decision.digest,
                verdict=outcome.decision.verdict, reasons=[r.model_dump() for r in outcome.decision.reasons],
                ran=outcome.ran, error=outcome.error, answers=answers or [],
            )
        except Exception as exc:  # noqa: BLE001 - the call is over; the next one cannot start without a log
            _LOG.error("the log cannot be written: %s", exc)
        return outcome


_LINK = re.compile(r"\A(?:https?://|www\.)|/|\.(?:com|org|net|io|info|app|dev|xyz|site|online|shop|example|co|ru|cn|me|link|top|click)\Z", re.I)


def _link_or_code(reason: Reason) -> bool:
    value = str(reason.value)
    return reason.detail == "a short code" or value.replace(" ", "").isdigit() or reason.detail == "url" and _LINK.search(value) is not None


def _pieces(text: str, size: int = 2000, overlap: int = 200) -> list[str]:
    """The older filter gets slow on long text, so it reads it in parts that overlap."""
    return [text[i:i + size + overlap] for i in range(0, max(len(text), 1), size)]


def _tidy(text: str) -> str:
    """Like canonical, but keeps case and line ends, because account numbers need both."""
    return text if text.isascii() else "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
