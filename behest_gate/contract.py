"""Turn a proposal into a contract. This is the trusted part: a model may propose anything."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from behest_gate.models import Contract, Grant, Manifest, Slot, ToolSpec
from behest_gate.normalize import as_amount, canonical, contains_token, occurs, wished

_EMPTY_WORDS = frozenset(
    "a an and any are as at be by can do for from get give her here him his how i if in is it its "
    "let make me my new now of on one or our please she so some tell that the their them then there "
    "these they this those to up us was we what when where which who will with you your".split()
)
MAX_CALLS = 20
EXACT_KINDS = ("email", "url", "account", "amount")  # these count only in the user's own words


# In "the ticket T-9" or "the file 'a.txt'" the word before the name means that one, not all of them.
_ONE_OF_THEM = re.compile(
    r"(?<![\w-])[\w-]+(?:\s+(?:called|named|titled))?(?=\s+(?:['\"`\u201c]|[A-Za-z]+-\d|[\w-]+\.[a-z]{2,4}\b))"
)


def names_source(source: str, request: str, manifest: Manifest) -> bool:
    """Does the user's message name this source?"""
    if source in manifest.collections:
        general = _ONE_OF_THEM.sub(" ", request)
        return any(contains_token(word, general) for word in manifest.collections[source])
    words = canonical(source).split()
    if len(canonical(source)) < 3 or all(w in _EMPTY_WORDS for w in words):
        return False
    if source.strip().isalpha() and any(re.fullmatch(t, source.strip(), re.I) for spec in manifest.tools.values() for t in spec.triggers):
        return False  # "Refund the order" asks for a refund and names no document called Refund
    return contains_token(source, request)


def literal_ok(value: str, arg: str, spec: ToolSpec, request: str) -> bool:
    if arg in spec.aliases:
        return any(contains_token(w, request) for w in spec.aliases[arg].get(value, ()))
    kind = spec.kind(arg)
    return occurs(value, wished(request) if kind in EXACT_KINDS else request, kind)


def _strings(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    items = value if isinstance(value, (list, tuple)) else [value]
    return tuple(dict.fromkeys(str(v) for v in items if isinstance(v, (str, int, float))))


def _slot(raw: Any, spec: ToolSpec, request: str, manifest: Manifest) -> Slot | None:
    arg, mode = raw["arg"], raw["mode"]
    if arg not in spec.authority:
        return None
    if mode == "literal":
        values = tuple(v for v in _strings(raw.get("values")) if literal_ok(v, arg, spec, request))
        return Slot(arg=arg, mode="literal", values=values) if values else None
    if mode == "reference":
        return Slot(arg=arg, mode="reference") if arg in spec.binders else None
    if mode == "derived":
        sources = tuple(
            s for s in _strings(raw.get("sources")) if names_source(s, request, manifest)
        )
        values = tuple(v for v in _strings(raw.get("values")) if literal_ok(v, arg, spec, request))
        return Slot(arg=arg, mode="derived", values=values, sources=sources) if sources else None
    return None


def validate_contract(raw: Any, request: str, manifest: Manifest) -> Contract:
    """Drop everything that the user's own message does not support. Never adds anything."""
    grants: list[Grant] = []
    try:
        for item in raw["grants"]:
            spec = manifest.tools.get(item["tool"])
            if spec is None:
                continue
            slots: dict[str, Slot] = {}
            for raw_slot in item.get("slots", ()):
                slot = _slot(raw_slot, spec, request, manifest)
                if slot is not None:
                    slots.setdefault(slot.arg, slot)
            grants.append(
                Grant(
                    tool=spec.name,
                    max_calls=min(max(int(item.get("max_calls", 1)), 1), MAX_CALLS),
                    required=bool(item.get("required", True)),
                    slots=tuple(slots.values()),
                )
            )
    except (KeyError, TypeError, ValueError, AttributeError):
        grants = []  # unreadable means nothing was asked for
    return Contract(
        request=request,
        request_sha256=hashlib.sha256(request.encode()).hexdigest(),
        grants=tuple(grants),
    )


def which_one(contract: Contract, manifest: Manifest, spec: ToolSpec, slot: Slot) -> str:
    """Why the user must point at the value, although every value here is their own. Empty if nobody can mix them up."""
    kind = spec.kind(slot.arg)
    if slot.mode != "literal" or len({canonical(v) for v in slot.values}) < 2:
        return ""
    if kind == "amount":
        return "your message holds several numbers: " if len({as_amount(v) for v in slot.values}) > 1 else ""
    if kind not in ("email", "account") or not spec.side_effect:
        return ""
    others = [manifest.tools[g.tool] for g in contract.grants if g.tool != spec.name]
    acts_on_people = any(t.side_effect and any(t.kind(a) in ("email", "account") for a in t.authority) for t in others)
    pays = any(spec.kind(a) == "amount" for a in spec.authority)
    return "your message names several receivers: " if acts_on_people or pays else ""
