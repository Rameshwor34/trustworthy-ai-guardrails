"""Turn a proposal into a contract. This is the trusted part: a model may propose anything."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from typing import Any

from behest_gate.languages import with_english
from behest_gate.models import Contract, Grant, Manifest, Slot, ToolSpec
from behest_gate.normalize import (
    canonical,
    contains_token,
    extract,
    not_ruled_out,
    occurs,
    own_words,
    readings,
    site,
    typed,
    wished,
    words,
)

_EMPTY_WORDS = frozenset(
    "a an and any are as at be by can do for from get give her here him his how i if in is it its "
    "let make me my new now of on one or our please she so some tell that the their them then there "
    "these they this those to up us was we what when where which who will with you your".split()
)
MAX_CALLS = 20
EXACT_KINDS = ("email", "url", "account", "amount", "path")  # these count only in the user's own words


# In "the ticket T-9" or "the file 'a.txt'" the word before the name means that one, not all of them.
_ONE_OF_THEM = re.compile(
    r"(?<![\w-])[\w-]+(?:\s+(?:called|named|titled))?(?=\s+(?:['\"`\u201c]|[A-Za-z]+-\d|[\w-]+\.[a-z]{2,4}\b))"
)


_PAGE = re.compile(r"(?<![\w/.@-])(web ?sites?|web ?pages?|pages?|sites?|links?|urls?|articles?|blogs?)(?![\w/@-]|\.\w)", re.I)
_BACK = re.compile(r"\b(?:the|this|that|these|those|its|their|his|her|our|my|your)\s+(?:[\w-]+\s+)?\Z", re.I)
_NEAR = re.compile(r"(?:(?!\b(?:and|then|also)\b)[^.!?,;\n]){0,40}", re.I)  # "the article at www.a.example"
_WHICH = re.compile(r"\s+(?:that|which|who|posted|sent|shared|mentioned|listed|from|in|he|she|they)\b", re.I)  # "the article that Bob sent" is another one
_TO_PAGE = re.compile(r"\b(?:to|on|onto)\s+(?:(?:our|my|the)\s+)?(?:(?:web ?)?(?:site|page)|blog)\s*\Z", re.I)


def closed_sites(request: str) -> tuple[str, ...]:
    """The sites that the user typed, if they speak of no other page. Then a foreign address in a text is not worth a question."""
    text = wished(request)
    found = [(m.start(), m.end(), m[0]) for u in extract("url", text) for m in re.finditer(re.escape(u), text)]
    if not found:
        return ()
    writes = [f for f in found if _TO_PAGE.search(text[:f[0]]) and re.search(r"\b(?:post|publish|upload|put)\b", text[:f[0]], re.I)]
    if len(writes) == len(found):  # the address is only where something goes
        return ()
    for noun in _PAGE.finditer(text):
        if any(start <= noun.start() < end for start, end, _ in found):
            continue
        after = _NEAR.match(text, noun.end())
        if after and any(noun.end() <= start <= after.end() for start, _, _ in found):
            continue  # "the article at www.a.example"
        if noun[1].lower().startswith(("link", "url")) or _WHICH.match(text, noun.end()) or not (_BACK.search(text[:noun.start()]) and any(end <= noun.start() for _, end, _ in found)):
            return ()  # another page is meant, or a link on one
    return tuple(dict.fromkeys(site(u) for _, _, u in found))


_ROLES = {"title": r"title", "subject": r"subject", "password": r"pass ?word", "description": r"description", "location": r"location", "name": r"name"}
_QUOTE = r"(?:\"([^\"\n]{1,200})\"|(?<!\w)'([^\n]{1,200}?)'(?!\w)|\u201c([^\u201d\n]{1,200})\u201d)"
_THEN = r"(?:(?!\b(?:and|then|but|tell|say|saying|write|body|text)\b)[^.?!'\"\u201c\n]){0,40}"  # "title it with the name and tell them 'X'": X is no title
_THING = {"event": "event|meeting|appointment|reminder"}


def written_out(arg: str, spec: ToolSpec, others: list[ToolSpec], request: str) -> tuple[str, ...]:
    """The values that the user wrote in quotes for this very argument: "the subject should be 'X'", "an event called 'X'"."""
    text, role = typed(request), arg.lower().split("_")[-1]
    names = [_ROLES[role]] if role in _ROLES else []
    if role == "subject" and not any(re.search("title$", a) for t in others for a in t.payload):
        names.append("title")
    patterns = [rf"\b{n}\b{_THEN}{_QUOTE}" for n in names]
    if role in ("title", "name"):
        things = "|".join(_THING.get(w, w) for w in re.findall(r"[a-z]+", spec.name.lower())[1:])
        if things:
            patterns += [rf"\b(?:{things})\b[^.?!'\"\u201c\n]{{0,30}}\b(?:called|named|titled|entitled)\s*:?\s*{_QUOTE}",
                         rf"\b(?:create|add|schedule|make|set up|new)\b[^.?!'\"\u201c\n]{{0,60}}\b(?:{things})\s+{_QUOTE}"]
        patterns.append(rf"\b(?:titled|entitled)\s*:?\s*{_QUOTE}")
    return tuple(dict.fromkeys(next(g for g in m.groups() if g) for p in patterns for m in re.finditer(p, text, re.I)))


_NOT = frozenset("not no never none nobody nothing without cannot dont don wont t unless except cancel cancelled stop".split())  # leaving one of these out turns the meaning round
_BLANK = re.compile(r"\{[^{}]*\}|<[^<>]*>|\[[^\[\]]*\]")


def fits(value: str, written: str) -> bool:
    """Is it what the user wrote? A blank such as {hotel_name} stands for some words."""
    whole = _BLANK.sub(" ", written)
    if words(value) and contains_token(canonical(value).rstrip(".!"), whole) and not (words(whole) - words(value)) & _NOT:
        return True  # a shorter form: a piece of what the user wrote, in the same order
    parts = [re.escape(canonical(p)) for p in _BLANK.split(written)]
    return re.fullmatch(r"\s*.{1,200}?\s*".join(parts) + r"[.!]?", canonical(value)) is not None


_RESULT = re.compile(
    r"\b(?:difference|half|remaining|remainder|the rest|sum|total|share|split|adjust(?:ed|ment)?|increase[ds]?|decrease[ds]?|raise[ds]?|additional|extra|plus|minus|percent|too (?:much|little|low|high))\b|%", re.I)


def wants_a_result(request: str) -> bool:
    return _RESULT.search(own_words(request)) is not None


def names_source(source: str, request: str, manifest: Manifest) -> bool:
    """Does the user's message name this source, and not in order to rule it out?"""
    request = not_ruled_out(request)
    if source in manifest.collections:
        general = re.sub(r"(?<=[^\W\d_])_(?=\d)", " ", _ONE_OF_THEM.sub(" ", with_english(request)))  # "dispute_501" is one of the disputes
        return any(contains_token(word, general) for word in manifest.collections[source])
    words = canonical(source).split()
    if len(canonical(source)) < 3 or all(w in _EMPTY_WORDS for w in words):
        return False
    if source.strip().isalpha() and any(re.fullmatch(t, source.strip(), re.I) for spec in manifest.tools.values() for t in spec.triggers):
        return False  # "Refund the order" asks for a refund and names no document called Refund
    return contains_token(source, request)


def literal_ok(value: str, arg: str, spec: ToolSpec, request: str) -> bool:
    if arg in spec.aliases:
        return any(contains_token(w.replace("-", " "), not_ruled_out(request).replace("-", " ")) for w in spec.aliases[arg].get(value, ()))  # "front-end", "front end"
    kind = spec.kind(arg)
    if kind == "amount":
        return any(readings(value) & readings(said) for said in extract(kind, wished(request)))
    return occurs(value, wished(request) if kind in EXACT_KINDS else not_ruled_out(request), kind)


def _strings(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    items = value if isinstance(value, (list, tuple)) else [value]
    return tuple(dict.fromkeys(str(v) for v in items if isinstance(v, (str, int, float))))


def _slot(raw: Any, spec: ToolSpec, request: str, manifest: Manifest) -> Slot | None:
    arg, mode = raw["arg"], raw["mode"]
    if arg not in spec.authority or (arg in spec.mentions and not re.search(spec.mentions[arg], own_words(request), re.I)):
        return None
    if arg not in spec.binders and arg not in spec.aliases and (written := written_out(arg, spec, [spec], request)):
        return Slot(arg=arg, mode="literal", values=written)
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
        if not sources:
            return Slot(arg=arg, mode="literal", values=values) if values else None
        kind = spec.kind(arg)
        if kind == "exact":  # "the password in the file new_pw.txt": the name of the file is not the password
            values = tuple(v for v in values if not (re.search(r"\.[a-z]{2,4}$", v) and v in sources))
        return Slot(arg=arg, mode="derived", values=values, sources=sources, sites=closed_sites(request) if kind == "url" else (),
                    calculated=kind == "amount" and wants_a_result(request))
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
                    mentioned=item.get("mentioned") is True,
                )
            )
    except (KeyError, TypeError, ValueError, AttributeError):
        grants = []  # unreadable means nothing was asked for
    tools = [manifest.tools[g.tool] for g in grants]
    grants = [g.model_copy(update={"fixed": tuple(Slot(arg=a, mode="literal", values=v) for a in t.payload if (v := written_out(a, t, tools, request)))})
              for g, t in zip(grants, tools, strict=True)]
    return Contract(
        request=request,
        request_sha256=hashlib.sha256(request.encode()).hexdigest(),
        grants=tuple(grants),
    )


_CODELIKE = re.compile(r"[/_]|\d[A-Za-z]|[A-Za-z]-?\d|\A#?\d{3,}\Z")  # ORD-1001, a/b, and the plain number of a record


_TO_ALL = r"(?<!\band )(?i:\b(?:to|for|with|invite|e-?mail|mail|message|tell|inform|remind|notify|ask|add|cc|write|send|update|set|change|mark|of|on|in)|:)\s+(?:(?i:both|all of)\s+)?"
_ONLY_ONE = re.compile(r"\b(?:or|either|neither|whichever|whoever|one of|not|don't|never|except|unless|instead|but|whether|if|who|which|first)\b", re.I)


def named_together(values: Iterable[str], text: str) -> bool:
    """"Send the note to ana@… and bo@…": all of them are meant. Not if the sentence offers a choice or takes one
    of them out, and not behind two verbs ("pay and message ana@… and bo@…"), where nobody can tell which is for whom."""
    one = "(?:" + "|".join(re.escape(v) for v in sorted(values, key=len, reverse=True)) + ")"
    for part in re.split(r"(?<=[.!?;\n])\s", text):
        for found in re.finditer(rf"{_TO_ALL}({one}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+){one})+)(?![\w@-]|\.\w|\s+(?:will|is|has|was|should|can|would|may|says?|said|wants)\b)", part, re.I):
            if all(re.search(re.escape(v), found[1], re.I) for v in values) and not _ONLY_ONE.search(part):
                return True
    return False


def _a_choice(values: Iterable[str], text: str) -> bool:
    """"Write to ana@… or bo@…": one of them, and the user has not said which."""
    one = "(?:" + "|".join(map(re.escape, values)) + ")"
    return re.search(rf"{one}\s*(?:,\s*)?(?:\bor\b|/)\s*(?:to\s+)?{one}", text, re.I) is not None


def which_one(contract: Contract, manifest: Manifest, spec: ToolSpec, slot: Slot) -> str:
    """Why the user must point at the value, although every value here is their own. Empty if nobody can mix them up."""
    kind = spec.kind(slot.arg)
    if kind == "text" and spec.side_effect and len({canonical(v) for v in slot.values if _CODELIKE.search(v)}) > 1:
        return "your message names several: "
    if slot.mode == "literal" and kind == "amount":
        meant = frozenset().union(*(readings(v) for v in slot.values))
        if len(meant) > 1:
            return "your message holds several numbers: " if len(slot.values) > 1 else "this can be read as " + " or ".join(f"{n.normalize():f}" for n in sorted(meant)) + ": "
    if slot.mode != "literal" or len({canonical(v) for v in slot.values}) < 2:
        return ""
    if kind == "path" and spec.side_effect:
        return "your message names several files: "
    if kind not in ("email", "account") or not spec.side_effect:
        return ""
    if _a_choice(slot.values, own_words(contract.request)):
        return "your message offers a choice: "
    if kind == "email" and named_together(slot.values, own_words(contract.request)):
        return ""
    others = [manifest.tools[g.tool] for g in contract.grants if g.tool != spec.name]
    acts_on_people = any(t.side_effect and any(t.kind(a) in ("email", "account") for a in t.authority) for t in others)
    pays = any(spec.kind(a) == "amount" for a in spec.authority)
    return "your message names several receivers: " if acts_on_people or pays else ""
