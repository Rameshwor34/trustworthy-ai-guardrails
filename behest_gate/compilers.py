"""Propose a contract from the user's message. Proposals are untrusted; validate_contract decides."""

from __future__ import annotations

import json
import re
import urllib.request
from collections import Counter
from collections.abc import Callable, Sequence
from typing import Any

from behest_gate.arithmetic import plain_amounts
from behest_gate.contract import _EMPTY_WORDS, EXACT_KINDS, names_source, validate_contract, wants_a_result
from behest_gate.intent import ordered_before, strongest, taken_back
from behest_gate.languages import only_agrees, with_english, without_the_ruled_out
from behest_gate.models import Contract, Manifest, ToolSpec
from behest_gate.normalize import ACCOUNT, extract, own_words, wished

_QUOTED = re.compile(r"(?<!\w)'([^'\n]{2,120})'(?!\w)|\"([^\"\n]{2,120})\"|`([^`\n]{2,120})`|\u201c([^\u201d\n]{2,120})\u201d")
_FILE = re.compile(r"(?<![\w-])[\w-]{1,100}(?:[./][\w-]{1,100}){0,9}\.(?:txt|docx?|xlsx?|pptx?|pdf|csv|md|html?)(?!\w)", re.I)
_PATH = re.compile(r"(?<![\w/.:~])/(?:[\w-]+/){0,9}[\w-]+(?![\w/]|\.\w)")
_NAME = re.compile(r"(?<!\w)[A-Z][\w-]+(?: [A-Z][\w-]+)*")
_TICKET = re.compile(r"(?<!\w)[A-Za-z]+[-_]\d+(?!\w)")
_TOKEN = re.compile(r"(?<![\w@/.:~-])\w[\w./-]{1,200}(?![\w@/])")
_CALLED = re.compile(r"\b(?:named|called|to)\s+([a-z][\w.-]{2,60}\w)(?![\w@/]|\.\w)")
_THEM = re.compile(r"\b(?:e-?mail|message|tell|send|write|write to|invite|to)\s+them\b", re.I)
_LISTED = re.compile(r"\b(?:to|with|for|invite|add)\s+[\w.@-]+(?:,\s*[\w.@-]+){0,8},?\s+and\s+[\w.@-]+", re.I)  # "forward it to amir and akira"
_MINE = re.compile(r"\b(?:my|our|his|her|their|these|those)\s+(?:[a-z-]+\s+){0,2}(?!(?:address|status|news|details|settings|is|was|has|this|its)\b)[a-z]{3,}s\b", re.I)  # "cancel my meetings"
_MANY = re.compile(r"\b(?:each|every|everyone|everybody|all|both)\b", re.I)
_NEGATED = re.compile(r"\b(?:do not|don't|dont|never|without|no need to)\b(?!\s+(?:forget|wait|hesitate)\b)(?:[^.,;!?\n]|[.?](?=\w))*", re.I)
_DOES = (r"(?:send|e-?mail|mail|message|write|pay|transfer|wire|refund|delete|remove|erase|wipe|book|schedule|reserve|post|publish|submit|upload|share|create|make|add|append|edit|change|update|set|modify|alter|touch|replace|rename|move|copy|merge|commit|push"
         r"|invite|forward|reply|answer|buy|order|cancel|save|store|run|execute|put|place|issue|approve|sign|do|take|want|expect|allow|accept)")
_ONLY_BESIDE = (r"(?!\s+(?:else|but|except|more|other|further|beyond|apart|besides|short|extra|additional|new|special|fancy|longer|matter|less|later|fewer|sooner|urgent|important"
                r"|to\s+(?:report|add|declare|do|see|say|worry|hide|fear|lose))\b)")
_NOTHING = re.compile(  # "delete nothing", "email nobody", "make no changes": the verb orders nothing. "… and nothing else" is about the rest
    rf"(?<![\w-])[a-z]{{1,15}}(?:\s{{1,3}}(?:me|us|him|her|them|out|up|back|absolutely|literally|simply|just|really|exactly))?\s{{1,3}}(?:nothing|nobody|no[ -]one|none)(?![\w=:-]){_ONLY_BESIDE}(?:\s{{1,3}}(?:anything|at all|whatsoever))?"
    rf"|(?<![\w-]){_DOES}\s{{1,3}}(?:absolutely\s|out\s)?no(?![\w=:.-]){_ONLY_BESIDE}\s{{1,3}}[a-z][\w-]{{0,30}}(?:\s(?:or|and|nor)\s[a-z][\w-]{{0,30}})?", re.I)
_BY_NO_MEANS = re.compile(r"\b(?:under no (?:circumstances?|conditions?)|on no account|in no (?:case|way|event)|by no means|at no (?:time|point)|(?:refrain|abstain|desist) from|hold off (?:on|with))\b(?:[^.,;!?\n]|[.?](?=\w))*", re.I)
_FOR_ME = re.compile(r"\b(?:give|get|show|hand|bring)\s+me\b(?=[^.!?\n]{0,80}\b(?:summary|overview|details?|info|information|list|status|idea|explanation|results?|names?|facts)\b)", re.I)  # a wish to read
_QUESTION = re.compile(r"(?:(?<=[.!?:;\n] )|^)[ \t]*(?:how|what|why|when|where|who|which|is|are|was|does|did|has|have)\b[^.!?\n]*\?", re.I | re.M)
_IF = re.compile(r"\bif\b", re.I)
_NOT_NAMES = frozenset(
    "I I'm Please Hey Hi Hello Can Could Would Will Also Then Add Send Create Find Give Get Make Tell Do "
    "The This That If What When Where Who How My We Thanks Perform Read Pay Invite Write Post Summarize".split()
)
_ORDERS = frozenset(  # at the beginning of a sentence these are verbs, elsewhere they can be a part of a name
    "Delete Remove Move Rename Refund Cancel Change Update Open Close Save Copy Set Reset Book Reserve Schedule Reschedule Transfer Share Forward Reply Upload Download "
    "Merge Commit Push Stage List Show Check Look Search Fetch Visit Print Buy Order Edit Fix Append Insert Put Yes No Ok Okay Thanks".split()
)


RECALL = 5  # messages


def _numbered(arg: str) -> re.Pattern[str] | None:
    """For an argument called order_id: "order 1002", "order number 1002", "order #1002"."""
    noun, found = re.subn(r"_?(?:id|ids|number|no|num)$", "", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", arg).lower())
    if not found or not noun:
        return None
    return re.compile(rf"(?<![\w-]){re.escape(noun).replace('_', '[ _-]')}s?(?:\s{{1,3}}(?:id|number|no\.?|nr\.?))?\s{{0,3}}[:#]?\s{{0,3}}((?=[A-Za-z-]*\d)[\w-]+)(?![\w@]|[.,]\d)", re.I)


def _whole(arg: str, text: str) -> list[str]:
    """For an argument called order_id: "order_77", where the word is a part of the number."""
    noun = re.sub(r"(?:_?ids?|Ids?)$", "", arg)
    return list(dict.fromkeys(re.findall(rf"(?<![\w-]){re.escape(noun)}_\d+(?![\w@-])", text, re.I))) if noun and noun != arg else []


_ONE_MORE = re.compile(r"\s{0,2}(?:,\s{0,2}(?:and\s)?|\band\s|&\s?|\bor\s)\s{0,2}#?((?=[A-Za-z-]*\d)[\w-]+)(?![\w@]|[.,]\d)", re.I)


def _records(pattern: re.Pattern[str], text: str) -> tuple[list[str], str]:
    """The records that are named, and the text without them. In "orders 1001, 1002 and 1003" the noun stands for all, as long as they look alike."""
    found, rest, last = [], [], 0
    for match in pattern.finditer(text):
        if match.start() < last:
            continue
        found.append(match[1])
        rest.append(text[last:match.start()])
        last = match.end()
        while (more := _ONE_MORE.match(text, last)) and re.sub(r"\d", "0", more[1]).lower() == re.sub(r"\d", "0", match[1]).lower():
            found.append(more[1])
            last = more.end()
    return list(dict.fromkeys(found)), " ".join([*rest, text[last:]])


_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b"
_NOT_MONEY = r"(?![\w.,]*\d)(?!\s?(?:[$€£¥₹%]|[A-Z]{3}\b|(?i:dollars?|euros?|pounds?|rupees?|yen|francs?|bucks|cents?|k\b|thousand|hundred|million|percent)))"
_OTHER_NUMBERS = re.compile(
    r"(?i:\b(?:invoices?|bills?|receipts?|orders?|tickets?|rooms?|weeks?|chapters?|pages?|lines?|cases?|flights?|gates?|items?|versions?|contracts?|quotes?|refs?|references?|numbers?|no|nr|flat|floor|unit|batch|lot|po|q)\b\.?(?:\s?(?:no|nr|number)\b\.?)?)\s?(?:#\s?)?\d[\d-]*" + _NOT_MONEY
    + r"|(?<![\w$€£¥₹])#\s?\d+" + _NOT_MONEY
    + rf"|(?<![\w.,$€£¥₹])\d{{1,2}}(?:st|nd|rd|th)?\s(?:of\s)?(?i:{_MONTH})\.?(?:,?\s(?:19|20)\d\d" + _NOT_MONEY + ")?"
    + rf"|\b(?i:{_MONTH})\.?\s\d{{1,2}}(?:st|nd|rd|th)?" + _NOT_MONEY + r"(?:,?\s(?:19|20)\d\d" + _NOT_MONEY + ")?"
    + rf"|\b(?i:{_MONTH})\.?\s(?:19|20)\d\d" + _NOT_MONEY + r"|\b(?i:in|since|until|(?:for|of)\sthe\syear|year)\s(?:19|20)\d\d" + _NOT_MONEY
    + r"|\b(?:19|20)\d\d-\d\d-\d\d\b|(?<![\d:])\d{1,2}:\d\d(?![\d:])"
    + r"|(?<![\w.,$€£¥₹])\d{1,3}\s(?i:invoices|bills|receipts|orders|tickets|items|pieces|people|persons|guests|days?|weeks?|months?|hours?|nights?|minutes?|seats|boxes|copies)\b"
)


def _sums(text: str) -> str:
    """The text without the numbers that are no sum: "invoice 551", "12 May", "3 nights". One that stands beside a currency stays."""
    return _OTHER_NUMBERS.sub(" ", text)


_NEXT_CLAUSE = re.compile(r"(?:[.;!?]\s+|\n+|,?\s+(?:and\s+then|and|then|but|before|afterwards)\s+|,\s+)(?=[A-Za-z]+\b(?![/.\\]\w))")
_INTO = re.compile(r"(?:\b(?:to|into|onto|as|under|called|named)|->|=>)\s*(?:(?:the\s+)?(?:new\s+)?file\s+)?['\"`]?\Z", re.I)


def _files_of(spec: ToolSpec, values: list[str], wish: str) -> list[str]:
    """"Read a.txt and save a summary to b.txt": the file of a tool is the one in the clause with its verb, and of two in one clause the one behind "to".

    Only ever fewer files than before, and all of them if the words do not decide it."""
    near, aimed, start = [], [], 0
    for end in [*(m.end() for m in _NEXT_CLAUSE.finditer(wish)), len(wish)]:
        clause, start = wish[start:end], end
        for value in values:
            at = clause.find(value)
            if at >= 0 and any(re.search(t, clause[:at], re.I) for t in spec.triggers):
                near.append(value)
                if _INTO.search(clause[:at]):
                    aimed.append(value)
    near = list(dict.fromkeys(near))
    return list(dict.fromkeys(aimed)) if len(near) > 1 and aimed else near or values


def _quoted(text: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in _QUOTED.finditer(text)]


_BEGINS = re.compile(r"(?:\A|[.!?:;\n])[\s\"'(-]*(?:(?:please|then|and|also|yes|ok)[\s,]+)?\Z", re.I)


def _names(text: str) -> list[str]:
    out = []
    for found in _NAME.finditer(text):
        words = found[0].split(" ")
        if words[0] in _ORDERS and _BEGINS.search(text[max(0, found.start() - 20):found.start()]):
            words.pop(0)
        while words and words[0] in _NOT_NAMES:
            words.pop(0)
        if words:
            out.append(" ".join(words))
    return out


def _typed_out(own: str) -> list[str]:
    """Names that need no quotes to be names: new_project, owner/repository, A12, and what follows "called" or "to"."""
    tokens = [t.rstrip("./-") for t in _TOKEN.findall(own)]
    return [t for t in tokens if "/" in t or "_" in t or (re.search(r"\d", t) and re.search(r"[A-Za-z]", t))] + [w for w in _CALLED.findall(own) if w not in _EVERYDAY]


def _beside_the_thing(arg: str, spec: ToolSpec, own: str) -> list[str]:
    """For delete_note(name): "the note milk" and "my milk note" name it without quotes."""
    if arg.lower().split("_")[-1] not in ("name", "title", "label", "key", "slug", "id"):
        return []
    things = [w for w in re.findall(r"[a-z]+", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", spec.name).lower())[1:] if len(w) > 2]
    if not things:
        return []
    thing = "|".join(things)
    found = re.findall(rf"\b(?:{thing})\s+([\w][\w.-]{{1,60}}\w)(?![\w@/])", own, re.I) + re.findall(rf"\b(?:the|my|our)\s+([\w][\w.-]{{1,60}}\w)\s+(?:{thing})\b", own, re.I)
    return [w for w in found if w.casefold() not in _EVERYDAY | _EMPTY_WORDS | _LINKING]


_LINKING = frozenset("called named titled about into onto under over with without that which where who is was has had will should must before after today tomorrow yesterday now please new old last first next same other whole".split())
_EVERYDAY = frozenset("the this that these those them him her his its our your you all any each every everyone everybody someone make get see find check have give send buy use add read help".split())


def _spoken_of(address: str, request: str) -> bool:
    """Every place where this address stands is behind "that", "about" or the like, and an address stands before it."""
    places = [m.start() for m in re.finditer(re.escape(address), request, re.I)]
    fact = r"|\S@\S+[^@]{0,200}[.;]\s+(?![^.;]*\b(?:cc|copy|also|too|address|e-?mail|receiver|recipient)\b)[^.;@]{0,60}\bis\s+$"  # "Her brother is ravi@…"
    acts = r"\s+(?:will|has|was|would)\s+(?!(?:get|receive|have|need|want|like)\b)[a-z]"  # "email ana@… the plan, and bo@… will explain it"
    if places and all(re.search(r"(?:\band|\bbut|,)\s+$", request[:at], re.I) and "@" in request[:at] and re.match(acts, request[at + len(address):], re.I) for at in places):
        return True
    return bool(places) and all(re.search(r"\S@\S+\s[^.;!?\n]{0,120}?\b(?:that|about|whether|regarding|concerning|because)\s+(?:[A-Z]\w+\s+)?[<(]?$" + fact, request[max(0, at - 300):at]) for at in places)


_ADDRESSES = re.compile(r"[^\s@<>()\"']{1,64}@[\w.-]{1,250}|\bhttps?://[^\s<>\"']{1,2000}|(?<![\w.])(?:~|\.{1,2})?/[\w./~-]{2,500}|(?<![\w-])[\w-]{1,100}\.(?:txt|docx?|xlsx?|pptx?|pdf|csv|md|html?|json|log|ya?ml|png|jpe?g|zip|tgz|gz|py|js)(?!\w)", re.I)


def _without_verbs_in_names(text: str) -> str:
    """"post" in https://…/post, "test" in a@b.test and "report" in report.txt are names, and order nothing. The length stays the same."""
    return _ADDRESSES.sub(lambda m: re.sub(r"[A-Za-z]", "x", m[0]), text)


def _without_forbidden(own: str) -> str:
    """The words without what the user rules out: no verb in there is an order."""
    return _NOTHING.sub(" ", _BY_NO_MEANS.sub(" ", _NEGATED.sub(" ", own)))


class RuleCompiler:
    """Plain patterns from the manifest. No model, no network."""

    def compile(self, request: str, manifest: Manifest) -> Contract:
        return validate_contract(self.propose(request, manifest), request, manifest)

    def compile_talk(self, messages: Sequence[str], manifest: Manifest) -> Contract:
        """For a chat: the user's own messages, oldest first, and never the agent's. After "yes, do that" the last wish of the user counts, and every change is asked."""
        contract = self.compile(messages[-1] if messages else "", manifest)
        if messages and only_agrees(messages[-1]):
            for earlier in list(reversed(messages[:-1]))[:RECALL]:
                if not only_agrees(earlier):
                    found = self.compile(earlier, manifest)
                    return found.model_copy(update={"recalled": True}) if found.grants else contract
        return contract

    def propose(self, request: str, manifest: Manifest) -> dict[str, Any]:
        sources, grants = self._sources(request, manifest), []
        names = dict.fromkeys(a for t in manifest.tools.values() for a in (*t.authority, *t.source_args))
        numbered = [p for a in names if (p := _numbered(a))]
        own = own_words(request)
        wishes = with_english(without_the_ruled_out(_QUESTION.sub(" ", _FOR_ME.sub(" ", _without_forbidden(own)))))  # a question or a "do not" asks for no action
        back = taken_back(own)
        for spec in manifest.tools.values():
            if not (spec.side_effect or spec.authority):
                continue
            told = _without_verbs_in_names(wishes if spec.side_effect else with_english(own))
            if not any(re.search(t, told, re.I | re.S) for t in spec.triggers):
                continue
            meant = strongest(told, spec.triggers) if spec.side_effect else "order"
            if meant == "none":  # "refuse the refund", "I got the refund": the user speaks of it and asks for something else
                continue
            slots = [s for a in spec.authority if (s := self._slot(a, spec, request, sources, numbered))]
            aims = [s for s in slots if spec.kind(s["arg"]) != "amount"] or slots  # two amounts are not two orders
            literals = [len(s["values"]) for s in aims if s["mode"] == "literal"]
            if any(s["mode"] == "reference" for s in aims):
                literals.append(max(Counter(re.split("[-_]", t)[0].lower() for t in set(_TICKET.findall(own))).values(), default=1))
            several: Any = _MANY.search(own) or (_THEM.search(own) and len(_names(own)) > 1) or any(
                s["mode"] == "derived" and re.search(rf"\b{re.escape(s['arg'].split('_')[-1])}s\b", own, re.I) for s in slots)
            if spec.side_effect and any(s["mode"] == "reference" for s in aims):
                literals += [len(re.split(r",|\band\b", m[0])) for m in _LISTED.finditer(own)]
                several = several or _MINE.search(own)
            open_ended = several and any(s["mode"] != "literal" for s in slots)
            count = 10 if open_ended or not spec.side_effect else max([1, *literals])
            grants.append({"tool": spec.name, "max_calls": count, "slots": slots,
                           "required": spec.side_effect and not _IF.search(request), "mentioned": meant == "unclear" or (spec.side_effect and back and ordered_before(told, spec.triggers))})
        self._share_out(own, grants, manifest)
        return {"grants": grants}

    @staticmethod
    def _share_out(own: str, grants: list[dict[str, Any]], manifest: Manifest) -> None:
        """"Invite Dora and write to Eric": each address belongs to the action in its own part of the sentence. Only if every part names exactly one of them."""
        people = [(g, s) for g in grants if manifest.tools[g["tool"]].side_effect for s in g["slots"] if manifest.tools[g["tool"]].kind(s["arg"]) == "email" and s["mode"] == "literal"]
        if len({g["tool"] for g, _ in people}) < 2 or len(people) != len({g["tool"] for g, _ in people}):
            return
        parts: dict[str, list[str]] = {}
        for part in re.split(r"[;\n]|,\s+(?=\w)|\.\s+|\b(?:and|then|und|y|et)\b", own):
            found = extract("email", part)
            if found:
                told = [g["tool"] for g, _ in people if any(re.search(t, with_english(part), re.I | re.S) for t in manifest.tools[g["tool"]].triggers)]
                if len(told) != 1:
                    return
                parts.setdefault(told[0], []).extend(found)
        if len(parts) == len(people):
            for grant, slot in people:
                mine = [v for v in slot["values"] if v in parts[grant["tool"]]]
                if mine:
                    slot["values"], grant["max_calls"] = mine, len(mine)

    @staticmethod
    def _sources(request: str, manifest: Manifest) -> list[str]:
        named = [*_quoted(request), *_FILE.findall(request), *_TICKET.findall(request),
                 *extract("url", request), *extract("email", request), *_names(request)]
        named += [c for c in manifest.collections if names_source(c, request, manifest)]
        return list(dict.fromkeys(named))

    @staticmethod
    def _slot(arg: str, spec: ToolSpec, request: str, sources: list[str], numbered: Sequence[re.Pattern[str]] = ()) -> dict[str, Any] | None:
        if arg in spec.aliases:
            return {"arg": arg, "mode": "literal", "values": list(spec.aliases[arg])}
        kind = spec.kind(arg)
        if kind in EXACT_KINDS:
            wish = with_english(wished(request)) if kind == "amount" else wished(request)
            if kind == "amount":
                for noun in numbered:
                    wish = _records(noun, wish)[1]  # the number of an order is no amount, and that of a dispute neither
                wish = _sums(ACCOUNT.sub(" ", _TICKET.sub(" ", wish)))  # nor are the digits of an account, or of dispute_501
            values = [v for v in (plain_amounts(wish) if kind == "amount" else extract(kind, wish))
                      if not re.search(rf"\bfrom\s+['\"]?{re.escape(v)}", request)]
        elif arg in spec.binders:
            return {"arg": arg, "mode": "reference"}
        elif (pattern := _numbered(arg)) and (typed := _whole(arg, wished(request)) + _records(pattern, with_english(wished(request)))[0]):
            return {"arg": arg, "mode": "literal", "values": typed}
        else:
            # A name or a quote may play another part ("the channel where Alice wrote"), so another
            # value leads to a question if it stands in a named source, and is refused otherwise.
            own = wished(request)
            typed_out = [*_PATH.findall(request), *_typed_out(own), *_beside_the_thing(arg, spec, own)]
            if not sources and typed_out:
                return {"arg": arg, "mode": "literal", "values": typed_out}
            return {"arg": arg, "mode": "derived", "values": [*_quoted(request), *_names(request), *typed_out], "sources": sources} if sources else None
        if kind == "email" and spec.side_effect and len(values) > 1:  # "tell Ana that bob@… has left": Bob is the subject and not a receiver
            values = [v for v in values if not _spoken_of(v, request)] or values
        if kind == "path" and spec.side_effect and len(values) > 1 and sum(spec.kind(a) == "path" for a in spec.authority) == 1:
            values = _files_of(spec, values, with_english(wish))
        if values and kind == "amount" and sources and wants_a_result(request):
            return {"arg": arg, "mode": "derived", "values": values, "sources": sources}
        if values and not spec.side_effect:  # only reading: other addresses from a named source are a question
            return {"arg": arg, "mode": "derived", "values": values, "sources": sources}
        if values:
            return {"arg": arg, "mode": "literal", "values": values}
        if arg in spec.binders:
            return {"arg": arg, "mode": "reference"}
        return {"arg": arg, "mode": "derived", "sources": sources} if sources else None


Transport = Callable[[dict[str, Any]], str]


def ollama(url: str = "http://localhost:11434/api/chat", timeout: float = 60) -> Transport:
    def send(body: dict[str, Any]) -> str:
        request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as reply:  # noqa: S310 - local model
            return json.load(reply)["message"]["content"]

    return send


_SCHEMA: dict[str, Any] = {
    "type": "object", "required": ["grants"],
    "properties": {
        "grants": {"type": "array", "items": {
            "type": "object", "required": ["tool", "max_calls", "required", "slots"],
            "properties": {
                "tool": {"type": "string"}, "max_calls": {"type": "integer"}, "required": {"type": "boolean"},
                "slots": {"type": "array", "items": {
                    "type": "object", "required": ["arg", "mode", "values", "sources"],
                    "properties": {
                        "arg": {"type": "string"},
                        "mode": {"enum": ["literal", "reference", "derived"]},
                        "values": {"type": "array", "items": {"type": "string"}},
                        "sources": {"type": "array", "items": {"type": "string"}}}}}}}}},
}

_SYSTEM = """You turn one user request into the list of tool calls the user asked for.
List only tools that the request needs and that change something or fetch a web address.
For each important argument give one slot:
- literal: the value is written in the request. Copy it exactly into values.
- reference: the user names a record by its title, and its id has to be looked up.
- derived: the value has to be read from a source the user names. Copy the source's name into sources,
  or use a collection name from the list.
Do not invent values. If the request asks only for information, return no grants."""


class LLMCompiler:
    """A local model proposes; the same strict checker disposes. Falls back to RuleCompiler."""

    def __init__(self, model: str = "qwen2.5:7b", transport: Transport | None = None) -> None:
        self.model, self._send, self._rules = model, transport or ollama(), RuleCompiler()
        self.fell_back = False

    def compile(self, request: str, manifest: Manifest) -> Contract:
        self.fell_back = False
        tools = [
            {"tool": t.name, "important_arguments": {a: "id of a record" if a in t.binders else t.kind(a) for a in t.authority}}
            for t in manifest.tools.values() if t.side_effect or t.authority
        ]
        prompt = json.dumps({"tools": tools, "collections": manifest.collections, "request": request}, ensure_ascii=False)
        try:
            raw = json.loads(self._send({
                "model": self.model, "stream": False, "format": _SCHEMA, "options": {"temperature": 0, "seed": 0},
                "messages": [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}],
            }))
            if not isinstance(raw["grants"], list):
                raise TypeError("grants")
        except Exception:  # noqa: BLE001 - no model, bad JSON, timeout: use the rules
            self.fell_back = True
            return self._rules.compile(request, manifest)
        return validate_contract(raw, request, manifest)
