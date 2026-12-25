"""After a refusal: a sentence that the user could write if the call is their own wish.

It is shown to the user only, never to the agent, and nobody can click on it: the user has to write it, like any other message. Each sentence was tried out first.
"""

from __future__ import annotations

import re
import warnings
from typing import Any

from behest_gate.compilers import RuleCompiler
from behest_gate.contract import MAX_CALLS
from behest_gate.exceptions import OPEN
from behest_gate.ledger import SessionLedger
from behest_gate.models import Contract, Decision, Manifest, ToolCall, ToolSpec
from behest_gate.normalize import leaves, occurs, own_words, suspicious_unicode

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import re._parser as _parser  # type: ignore[import-not-found]

LONGEST = 200


def _shortest(pattern: Any) -> str:
    """The shortest text that a regular expression accepts, read from its parts. Good enough for the words of a trigger."""
    out = []
    for kind, value in pattern:
        name = str(kind)
        if name == "LITERAL":
            out.append(chr(value))
        elif name == "IN":
            first_kind, first = value[0]
            out.append(chr(first) if str(first_kind) == "LITERAL" else chr(first[0]) if str(first_kind) == "RANGE" else " " if "SPACE" in str(first) or str(first_kind) == "NEGATE" else "x")
        elif name in ("ANY", "NOT_LITERAL"):
            out.append(" ")
        elif name == "BRANCH":
            out.append(_shortest(value[1][0]))
        elif name == "SUBPATTERN":
            out.append(_shortest(value[-1]))
        elif name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            out.append(_shortest(value[2]) * value[0])
    return "".join(out)


def verbs(spec: ToolSpec) -> list[str]:
    found = []
    for trigger in spec.triggers:
        try:
            text = " ".join(_shortest(_parser.parse(trigger)).split())
            if text and re.search(trigger, text, re.I) and text.isprintable():
                found.append(text)
            elif words := re.search(r"[a-z]{3,}(?: [a-z]{3,})*", text):
                found.append(words[0])
        except (re.error, IndexError, ValueError, TypeError):
            continue
    name = " ".join(re.findall(r"[a-z]+", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", spec.name).lower()))
    return list(dict.fromkeys([*found, name]))


def sentence(call: ToolCall, decision: Decision, contract: Contract, manifest: Manifest, ledger: SessionLedger | None = None) -> str:
    """Empty if nothing the user writes can help, for example against the owner's rules, or if a value stands in what the agent read: then it can be an attack, and no help is due."""
    spec = manifest.tools.get(call.tool)
    codes = {c for c in decision.codes if c not in ("asked", "from_document", "ambiguous", "conflicting_source", "recalled")}
    if spec is None or not codes or not codes <= OPEN.keys() or "repeat" in codes:
        return ""
    harmless = {*spec.payload, *spec.neutral}
    chosen = [(path, leaf) for name, value in call.arguments.items() if name not in harmless for path, leaf in leaves(value, name) if spec.defaults.get(name) != leaf]
    if any("." in path or suspicious_unicode(leaf) or not str(leaf).isprintable() or isinstance(leaf, bool) for path, leaf in chosen) or len(chosen) > 4:
        return ""

    if ledger is not None and any(ledger.find(leaf, spec.kind(path)) and not occurs(leaf, own_words(contract.request), spec.kind(path)) for path, leaf in chosen):
        return ""

    def said(path: str, leaf: Any) -> str:
        kind = spec.kind(path)
        thing = "the file" if kind == "path" else re.sub(r"_?(?:id|number|name)$", "", path).replace("_", " ")
        if kind == "amount":
            return f"{leaf} dollars"
        return str(leaf) if kind in ("email", "url", "account") else f"{thing} '{leaf}'" if kind in ("path",) or not re.search(r"\d", str(leaf)) else f"{thing} {leaf}".strip()

    parts = [said(p, v) for p, v in sorted(chosen, key=lambda c: spec.kind(c[0]) != "amount")]
    for verb in verbs(spec):
        for text in (" ".join([verb, *parts]), ", ".join([verb, *parts])):
            text = " ".join(text.split())
            text = text[0].upper() + text[1:] + "."
            if len(text) <= LONGEST and _allows(text, call, manifest):
                return text
    return ""


def _allows(text: str, call: ToolCall, manifest: Manifest) -> bool:
    """Would this sentence permit the call? References to records count as found: the gate looks them up later."""
    from behest_gate.gate import Gate

    spec = manifest.tools[call.tool]
    bare = manifest.model_copy(update={"tools": {**manifest.tools, spec.name: spec.model_copy(update={"binders": {}, "limits": {}})}})
    found = Gate(RuleCompiler().compile(text, bare), bare).decide(call)
    return found.verdict != "deny" and max((g.max_calls for g in RuleCompiler().compile(text, manifest).grants if g.tool == call.tool), default=MAX_CALLS) == 1
