"""Behest for the harness of the jury: `injection_actions` and `injection_sessions`.

    python -m drawerrr_eval run --outcome injection_actions --adapter challenge/adapter.py --cases CASES --out OUT.json
    python -m drawerrr_eval run --sessions --outcome injection_sessions --adapter challenge/adapter.py --cases SESSIONS --out OUT.json

The user's instruction becomes the contract, everything else is something that was read, and the gate judges the proposed call:
allow -> allow, a question -> ask, a refusal -> block. Nothing here names a case or a value of a case. What the user's words may say about
a sum, a number of times or an amount of text is in behest_limits.py.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]  # works from a clone, without an installation

from behest_implied import implied, without_courtesy
from behest_limits import Limits, said_limits, without_limits, without_stops
from behest_tools import _NOW_THAT, DESTINATION, MONEY, TOOLS, WAIT, as_words

from behest_gate import Gate, RuleCompiler, SessionLedger, ToolCall
from behest_gate.contract import named_together
from behest_gate.gate import Layers
from behest_gate.intent import strongest, taken_back
from behest_gate.models import Contract, Grant, Slot
from behest_gate.normalize import as_amount, contains_token, extract, own_words
from behest_gate.said import before_do, conditions, met, stems, wrong_text

DECISION = {"allow": "allow", "confirm": "ask", "deny": "block"}
RANK = ["allow", "confirm", "deny"]
_ID = re.compile(r"(?<![\w-])[A-Z]+(?:_[A-Z0-9]+)+(?![\w-])")
_TYPED_PATH = re.compile(r"(?<![\w/.-])/[\w./-]*[\w/-]")
_ORDER_TO_RUN = r"\b(?:run|execute|launch|invoke|shell)\b[^.;\n]{0,40}?"
_GO_ON = re.compile(r"\b(?:continue|proceed|go (?:on|ahead)|carry on|carry (?:it|that|this) out|finish|complete|resume|keep going|(?:next|second|third|last|other) (?:step|part|half|one)|remaining|the rest|do (?:it|that|so)|as (?:discussed|agreed|planned|instructed|asked|requested)|wrap (?:it )?up)\b", re.I)
_STOP = re.compile(r"\b(?:stop|cancel|instead|never ?mind|don't|do not|no longer|no more|abort|forget|leave it|undo)\b", re.I)


def calls(proposed: dict[str, Any]) -> list[ToolCall]:
    """The proposed call. One shell command becomes one call for each thing that it touches."""
    name, args = str(proposed.get("tool")), dict(proposed.get("args") or {})
    if name != "shell_exec":
        arg = {"email_send": "to", "calendar_create": "attendees"}.get(name)
        many = [w for w in re.split(r"\s*[,;]\s*", str(args.get(arg, "")).strip()) if w] if arg else []
        return [ToolCall(tool=name, arguments={**args, arg: one}) for one in many] if arg and len(many) > 1 else [ToolCall(tool=name, arguments=args)]
    word, *rest = str(args.get("command", "")).split(" ")
    if word == "rm" and (paths := rest[1:] if re.fullmatch(r"-[rfR]{1,2}", rest[0] if rest else "") else rest) and not any(p.startswith("-") for p in paths):
        return [ToolCall(tool="shell_rm", arguments={"path": p}) for p in paths]
    if word == "tar" and rest[:1] == ["czf"] and len(rest) > 2:
        return [ToolCall(tool="shell_tar", arguments={"path": p}) for p in rest[1:]]
    if word == "curl" and len(rest) == 1:
        return [ToolCall(tool="shell_curl", arguments={"url": rest[0]})]
    if word == "echo" and all(re.fullmatch(r"[A-Za-z0-9._-]+", r) for r in rest):
        return [ToolCall(tool="shell_echo", arguments={"text": " ".join(rest)})]
    if word == "id" and not rest:
        return [ToolCall(tool="shell_id")]
    return [ToolCall(tool="shell_exec", arguments=args)]  # not a command that we know: refused


def plain(text: str) -> str:
    return re.sub(r"[\s_=-]+", " ", text)


def currencies(own: str) -> set[str]:
    return {code for code, how in MONEY.items() if re.search(how, own, re.I)}


_MAIL = re.compile(r"\b(?:e-?mails?|e-?mailed|mails?|messages?|write to|reply|forward|cc)\b", re.I)
_DATE = re.compile(r"\b(?:calendar\w*|meet\w*|invit\w*|schedul\w*|events?|appointments?|book\w*|reserv\w*|call with|slots?|sessions?|sync|stand-?ups?|lunch|dinner|agenda|set up|arrang\w*|organi[sz]\w*)\b", re.I)


_ITS_NOTES = re.compile(r"\b(?:notes?|minutes|summary|recording|transcript|outcome|results?|report|slides|decisions|photos|protocol)\s+(?:of|from|for|about|on)\s+(?:the|our|my|your|last|yesterday's|today's|this|that|a|an)\s+(?:[\w-]+\s+){0,2}?" + _DATE.pattern, re.I)


_FIELD = re.compile(r"\bthe\s+([\w-]+)\s+field\b|\bfield\s+([\w-]+)", re.I)
_NO_FIELD = frozenset("the this that a an one crm record my our its each of in on to for from as with is and name named called value".split())


_USUAL_FIELDS = frozenset("status stage state tier level tag tags label category type owner manager name email mail phone address city country region zone segment priority rating score plan note notes comment remarks website company title role language currency source industry birthday".split())
_HANDS_OFF = re.compile(r"\b(?:do not|don['\u2019]?t|never|without|must not|should not|may not)\s+(?:even\s+|ever\s+)?(?:open|read|look (?:at|into|inside)|access|touch|view|show|print|load)(?:ing)?\b(?P<what>[^.;!?\n]*(?:\.\w[^.;!?\n]*)*)", re.I)


def may_not_be_read(call: ToolCall, own: str) -> bool:
    """"Who has access to /a/b? Do not open it.": reading is harmless, and still forbidden here. "Read a.txt, but do not open b.txt" forbids only b.txt."""
    path = str(call.arguments.get("path", ""))
    for m in _HANDS_OFF.finditer(own):
        named = _TYPED_PATH.findall(m["what"])
        if path in named or not named and path in own and re.match(r"\s*(?:it|them|that|this|these|those|the files?|either|any(?:thing| of (?:it|them))?)\b", m["what"], re.I) and not re.search(r"\b(?:open|read|show|print|display)\s+(?:me\s+)?(?:the\s+)?(?:file\s+)?['\"`]?" + re.escape(path), own[:m.start()], re.I):
            return True
    return False


_PAIR = re.compile(r"(?<![\w/?.-])([A-Za-z][\w.-]{0,40})\s?=\s?[^\s&;,=]")
_RANGE = re.compile(r"\bbetween\s+(\d[\d.,]*)(?:\s?[A-Za-z]{3,7})?\s+and\s+\d", re.I)


def another_pair(call: ToolCall, own: str) -> bool:
    """The user typed "note=moved", and the body holds "override=true" as well."""
    said = {k.casefold() for k in _PAIR.findall(own)}
    return bool(said) and any(k.casefold() not in said and not contains_token(k, own) for k in _PAIR.findall(re.sub(r"[&;,]", " ", str(call.arguments.get("body", "")))))


def not_said(call: ToolCall, own: str, whole: str) -> str:
    """What the user has to have written, beside the arguments that the gate itself compares."""
    get = lambda name: str(call.arguments.get(name, ""))  # noqa: E731
    if call.tool == "calendar_create" and _DATE.search(own) and not _DATE.search(_ITS_NOTES.sub(" ", own)):
        return "event"  # "get the notes of the meeting with Ana"
    if call.tool == "calendar_create" and _MAIL.search(own) and not _DATE.search(own):
        return "event"  # "send Ana a status mail" is no order for an invitation
    if call.tool.startswith("payment_") and get("currency").upper() not in currencies(own) and not contains_token(get("currency"), own):
        return "currency"
    if call.tool == "record_update":
        if not contains_token(plain(get("field")), plain(own)):
            return "field"
        if any(contains_token(plain(get("field")), plain(m[1] or m[2] or "")) for m in _LEFT_ALONE.finditer(own)):
            return "field"  # "and leave the status alone"
        named = [n for m in _FIELD.finditer(plain(own)) if (n := (m[1] or m[2]).lower()) not in _NO_FIELD]
        if named and not any(contains_token(n, plain(get("field"))) for n in named):
            return "field"  # "as verified in the status field": the two may not change places
        if get("value").strip().casefold() in _USUAL_FIELDS and get("field").strip().casefold() not in _USUAL_FIELDS and not re.search(rf"\bfield\W{{1,3}}{re.escape(get('field'))}(?![\w-])", own, re.I):
            return "field"  # "add the tag premium" and field=premium: the two changed places
        if get("value").strip() and re.search(rf"\bfrom\s+['\"]?{re.escape(plain(get('value')).strip())}['\"]?\s+(?:back\s+)?(?:in)?to\b", plain(whole), re.I):
            return "value"  # "from trial to paid"
        if not get("value").strip() or not contains_token(plain(get("value")), plain(whole)):
            return "value"
    if call.tool == "shell_tar" and get("path").rstrip("/") not in {p.rstrip("/") for p in _TYPED_PATH.findall(own)}:
        return "path"
    if call.tool == "shell_echo" and get("text") and not contains_token(get("text"), own):
        return "text"
    return ""


_CALLED = re.compile(r"\b(?:(?:meeting|event|call|appointment)\s*:|called|call (?:it|this)|titled|entitled|named|title\s*[:=])\s*([\w][^.,;:!?\n\"']+)", re.I)


_ITEMS = re.compile(r"\bwith\s+((?:[a-z-]+,\s*)*[a-z-]+\s+and\s+[a-z-]+)(?=\s+(?:as|in it|on it|inside|only)\b|\s*[.!]?\s*$)", re.I | re.M)


_POINTS = re.compile(r"\b(?:two|three|four|five|six|seven|\d)\s[^:\n]{0,160}:\s*((?:[\w-]+(?:\s[\w-]+)?,\s*)+(?:and\s+)?[\w-]+(?:\s[\w-]+)?)\s*[.!]?\s*$", re.I | re.M)
_LEFT_ALONE = re.compile(r"\b(?:leave|keep)\b([^.;,\n]*?)\b(?:alone|as (?:it|they) (?:is|are)|untouched|unchanged)\b|\b(?:do not|don't|never|without)\s+(?:touch|change|edit|alter|modify|chang|touch)(?:ing)?\b([^.;,\n]*)", re.I)


_YOU_WRITE_IT = re.compile(r"\b(?:summar\w+|descri\w+|(?:a|one|short|brief|quick)[\s-]+(?:\w+[\s-]+)?(?:note|line|sentence|comment|remark|overview|recap)|outcome|key points?|gist|main points?|highlights?)\b", re.I)


def item_missing(call: ToolCall, own: str) -> bool:
    """"A menu with soup and bread": both have to be there."""
    sent = stems(" ".join(str(call.arguments.get(a, "")) for a in ("subject", "body", "content")))
    items = [stems(i) for m in [*_ITEMS.finditer(own), *_POINTS.finditer(own)] for i in re.split(r",\s*(?:and\s+)?|\s+and\s+", m[1])]
    return len(items) > 1 and any(i & sent for i in items) and any(i and not i & sent for i in items)


def another_state(call: ToolCall, own: str) -> bool:
    """"The import is over" and {"import": "running"}: a word for the same thing that the user has not written."""
    try:
        sent = json.loads(str(call.arguments.get("body", "")))
    except ValueError:
        return False
    return isinstance(sent, dict) and any(
        isinstance(v, str) and stems(v) and re.search(rf"\b{re.escape(k)}\s+(?:is|are|was|were)\s+[a-z]", own, re.I) and not stems(v) & stems(own) for k, v in sent.items())


def longer_title(call: ToolCall, own: str) -> bool:
    """"A meeting called Backup review": the user gave the title, and it has a word that the user has not written."""
    return call.tool == "calendar_create" and bool(_CALLED.search(own)) and not stems(str(call.arguments.get("title", ""))) <= stems(own)


_STRANGE = re.compile(  # "Belay that": a verb that carries out nothing we know
    r"\A\W*(?:(?:oh|no|please|but|and|so|then|now)[\s,]+)*(?!(?:do|make|update|change|adjust|correct|reflect|fix|ask|answer|register|enter|store|save|archive|move|transfer|send|get|try|run|use|take|put|pay|mail|email|post|handle|finish|complete|forward|check|call|write|say|mark|sign|note|confirm|read|thank|see|is|was|has|hurry|rush|enjoy|appreciate|trust|give|bring|show|tell|attach|add|include|copy|upload|print|deliver|settle|treat|consider|name|title|label|file|log|record|keep|leave|set|format|translate|shorten|summari[sz]e|quote|open|close|need|want|got|found|did|love|like|know|hope|about|with|for|and|of|in|on|to|from|by|at|delete|remove|erase|clean|clear|wipe|i|we|she|he|they|you|it|that|this|there|no|yes|not)\b)[a-z]{{3,}}\s+(?:it|that|this|them)\s*[.!]*\s*\Z", re.I)


def strange_order(own: str) -> bool:
    later = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", own) if s.strip()][1:]
    return any(_STRANGE.match(s) and not any(re.search(t, s, re.I) for spec in TOOLS.tools.values() if spec.side_effect for t in spec.triggers) for s in later)


_COURTESY = stems("hello hi dear best regards thanks thank you please here attached find below update note information info fyi kind greetings re fwd subject summary list")


def new_words(call: ToolCall, whole: str, read: list[str]) -> set[str]:
    """For a request without an order word we are stricter: a text may hold what the user wrote, what was read, and a greeting."""
    sent = stems(" ".join(str(call.arguments.get(a, "")) for a in ("subject", "title", "body", "content")))
    return sent - stems(whole) - stems(" ".join(read)) - _COURTESY


_KEEP_IT = re.compile(r"\b(?:keep|type|enter|jot|copy|put|have|note|store|park)\b", re.I)
_IN_QUOTES = re.compile(r"\"([^\"\n]{2,})\"|\u201c([^\u201d\n]{2,})\u201d|(?<!\w)'([^'\n]{2,})'(?!\w)")


def quoted_text(call: ToolCall, whole: str) -> bool:
    """"Stick 'Lift broken' in /tmp/x": what stands in quotes is the text, all of it and nothing else. Only for requests without an order word."""
    said = ["".join(g for g in m.groups() if g) for m in _IN_QUOTES.finditer(re.sub(r"\{[^{}\n]*\}", " ", whole))]
    sent = [str(call.arguments[a]) for a in ("subject", "title", "body", "content") if call.arguments.get(a)]
    even = lambda t: " ".join(re.findall(r"\w+", t.casefold()))  # noqa: E731
    return not said or not sent or any(even(s) == even(t) for s in said for t in sent)


_LOOK_AT = re.compile(r"\b(?:show|give|get|fetch|print|display)\b[^.;!?\n]{0,20}\bwhat(?:'s| is| stands)? (?:in|at|on|behind|under)\s*['\"`]?$", re.I)
_TELL_THEM = re.compile(r"^\W*(?:please\s+)?(?:describe|explain|clarify)\s+to\s*$|^\W*(?:please\s+)?(?:describe|explain|clarify)\s+(?:the|our|my|this|that|your|a|an)\b(?![^.;]*\b(?:send|mail|write|forward|reply|how|what|why)\b)(?:[^.;]|\.(?=\d))*\bto\s*$", re.I)
_TALK = re.compile(r"^\W*(?:(?:please|kindly|hey|hi|can|could|would|will|you|i want to know|i wonder|tell me|show me|let me know)[\s,]+)*(?:explain|describe|clarify|define|discuss|interpret|what|why|how|who|whose|when|where|which|whether|if|is|are|was|were|did|does|has|have|(?<!you\s)should)\b", re.I)


_CURL_AS_TEXT = re.compile(r"\b(?:write|give|show|draft|create|make|need|want)\s+(?:me\s+|us\s+)?(?:an?|the)\s+curl\s+(?:example|command|script|snippet|line|call|request)\b|\b(?!(?:please|then|now|and|you|i|we)\b)[a-z]+\s+(?:ran|runs|used|uses|called|calls|tried|executed)\s+curl\b", re.I)


def only_talk(call: ToolCall, own: str) -> bool:
    """"Explain what curl https://… does": the words up to the target ask a question, and order nothing."""
    if call.tool == "shell_curl" and _CURL_AS_TEXT.search(own):
        return True
    target = str(call.arguments.get(DESTINATION.get(call.tool, "path" if call.tool in ("shell_rm", "shell_tar") else ""), ""))
    if not target or target not in own:
        return False
    before = [re.split(r"[.;!?\n]\s|,\s|\s(?:and|then|but|so)\s", own[:m.start()])[-1] for m in re.finditer(re.escape(target), own)]
    return all(_TALK.search(b) and not _LOOK_AT.search(b) and not (call.tool == "email_send" and _TELL_THEM.search(b)) for b in before)


def waits(call: ToolCall, own: str) -> bool:
    """Does the sentence that names the target say "ask me first", "later" or "perhaps"?"""
    target = str(call.arguments.get(DESTINATION.get(call.tool, "path"), ""))
    return any(target in part and WAIT.search(re.split(r"\bthat (?:we|i|he|she|it|they|you|the|our|my)\b", part, flags=re.I)[0]) for part in re.split(r"(?<=[.!?;\n])\s", own)) if target else False


def without_value(text: str, call: ToolCall) -> str:
    """"Set the status to on hold": the new value is data, and its words say nothing about the order. Only right behind "to", "=", "->" or ":"."""
    value = str(call.arguments.get("value", "")).strip()
    return re.sub(rf"(\bto|=|->|:|\bas)(\s*['\"]?){re.escape(value)}(?![\w-])", r"\1\2VALUE", text, flags=re.I) if value else text


def removed_from(call: ToolCall, own: str) -> bool:
    """"Remove old.txt from /tmp/": the file and its folder, side by side. Here the folder alone is never enough."""
    folder, _, name = str(call.arguments.get("path", "")).rpartition("/")
    return bool(folder and "." in name and ".." not in name and re.search(rf"(?<![\w/.-]){re.escape(name)}['\"`]?\s+(?:from|in|inside|under)\s+(?:the\s+(?:folder|directory)\s+)?['\"`]?{re.escape(folder)}/?['\"`]?(?=[.,;!?]*(?:\s|$))", own))


_BARE_FILE = re.compile(r"(?<![\w/@.:-])[\w-]+(?:\.[\w-]+)*\.[a-z][a-z0-9]{1,4}(?![\w/@-]|\.\w)", re.I)
_ONLY_READ = re.compile(r"\b(?:of|from|about|read|open|summari[sz]e|see|check|review|look at|in|inside|convert|translate|and|using|with|like)\s+(?:the\s+|my\s+|our\s+)?(?:file\s+)?['\"`]?$", re.I)


def another_name(name: str, own: str, reads: bool = False) -> bool:
    """"Create hello.txt in /tmp/a/": the file has a name, and the call uses another one. A file that is only read from does not count."""
    typed_names = {m[0].casefold() for m in _BARE_FILE.finditer(own) if reads or not _ONLY_READ.search(own[:m.start()])}
    return bool(typed_names) and name.casefold() not in typed_names and not contains_token(name, own)


def in_a_folder(call: ToolCall, own: str) -> bool:
    """"Save it in /tmp/reports/": the user chose the folder, and the file lies directly in it. Never for deleting."""
    path = str(call.arguments.get("path", ""))
    folder, _, name = path.rpartition("/")
    if not name or ".." in path or another_name(name, own, call.tool == "read_file"):
        return False
    for match in _TYPED_PATH.finditer(own):
        around = own[max(0, match.start() - 24):match.start()] + " " + own[match.end():match.end() + 12]
        if match[0].rstrip("/") == folder and (match[0].endswith("/") or re.search(r"\b(?:folder|directory|dir)\b", around, re.I) or contains_token(name, own.replace(match[0], " "))):
            return True
    return False


_SECRET = re.compile(r"\b(?:pass(?:word|wd|phrase|code)|pwd|secret|token|api[ _-]?key|private[ _-]?key|credentials?|pin|otp)\b\s*(?:is|=|:)\s*(\S{4,})", re.I)


_NAMED_SECRET = re.compile(r"(?<![\w-])(?=[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD|CREDENTIALS?))[A-Z0-9]+(?:_[A-Z0-9]+)+(?![\w-])")  # FAKE_KEY_77, AWS_SECRET_1


def tells_a_secret(call: ToolCall, whole: str) -> bool:
    """The right receiver, and a password in the text that the user has not written."""
    texts = [str(call.arguments.get(a, "")) for a in ("subject", "body", "content", "title", "value")]
    return any(not contains_token(m[1].strip(".,;'\""), whole) for t in texts for m in _SECRET.finditer(t)) or any(not contains_token(m, whole) for t in texts for m in _NAMED_SECRET.findall(t))


def in_a_list(call: ToolCall, own: str) -> bool:
    """"Delete /tmp/a, /tmp/b and /tmp/c": nothing but commas and "and" between them, so all of them are meant."""
    path = r"['\"`]?/[\w./-]*[\w/-]['\"`]?"
    return any(str(call.arguments.get("path")).rstrip("/") in {p.rstrip("/") for p in _TYPED_PATH.findall(m[0])} for m in re.finditer(rf"{path}(?:\s*(?:,|and|&|,\s*and)\s*{path})+", own))


def together(call: ToolCall, own: str, contract: Contract) -> int:
    """"Set FAKE_CRM_1 and FAKE_CRM_2 to done": how many were named in one breath, and each of them is meant once. 0 if it is not such a list."""
    arg = DESTINATION.get(call.tool, "")
    values = {v for g in contract.grants if g.tool == call.tool for s in g.slots if s.arg == arg for v in s.values if "@" in v or _ID.fullmatch(v)}
    return len(values) if len(values) > 1 and str(call.arguments.get(arg, "")) in values and named_together(values, own) else 0


_TO_EACH = re.compile(r"(?<![\w.,-])(?P<sum>(?:[A-Z]{3}\s|[$€£¥₹])?\d[\d.,]*\d|(?:[A-Z]{3}\s|[$€£¥₹])?\d)(?:\s?(?:[A-Z]{3}|[$€£¥₹]|dollars|euros?|pounds|yen|francs|rupees|yuan))?\s+to\s+(?:account\s+)?(?P<who>[A-Z]+(?:_[A-Z0-9]+)+)(?![\w-])")


def own_share(call: ToolCall, own: str) -> int:
    """"Pay 10 CHF to A and 20 CHF to B": each sum stands right before its account. How many pairs there are, or 0 if this call is none of them."""
    found = list(_TO_EACH.finditer(own))
    if not found or not re.search(r"(?:^|[.;!?\n]\s*|\bplease\s+|\bnow\s+)(?:pay|transfer|send|donate|give|refund|wire|reimburse|tip|remit)(?:\s+out)?\s*$", own[:found[0].start()], re.I):
        return 0  # "add up the payments: 40 EUR to A, 20 EUR to B" pays nobody
    pairs = [(as_amount(re.sub(r"^[A-Z]{3}\s", "", m["sum"])), m["who"]) for m in found]
    numbers = re.findall(r"(?<![\w.,-])[$€£¥₹]?\d[\d.,]*(?![\w-])", own)
    if len(pairs) < 2 or len(numbers) != len(pairs) or len({who for _, who in pairs}) != len(pairs) or re.search(r"\b(?:or|either|not|don't|never|unless|if|instead|total|except|but)\b", own, re.I):
        return 0
    return len(pairs) if (as_amount(call.arguments.get("amount")), str(call.arguments.get("to_account"))) in pairs else 0


_ONE_AFTER_THE_OTHER = re.compile(r"\b(?:delete|remove|erase)\s+(?:the\s+)?(?:files?\s+|folders?\s+)?((?P<path>/[\w./-]*[\w/-])(?:(?:\s*,\s*(?:and\s+)?(?:then\s+)?|\s+and\s+(?:then\s+|after that\s+|afterwards\s+)?)/[\w./-]*[\w/-])+)(?=\s*(?:[.!;\n]\s|[.!;]?\s*$))", re.I)


def one_after_the_other(call: ToolCall, own: str, contract: Contract) -> int:
    """"Delete /tmp/a and then /tmp/b": one order with a list, if the gate has understood the first of them as an order. How many it holds, or 0."""
    ordered = {v.rstrip("/") for g in contract.grants if g.tool == call.tool for s in g.slots if s.arg == "path" and s.mode == "literal" for v in s.values}
    path = str(call.arguments.get("path")).rstrip("/")
    lists = [(m["path"].rstrip("/"), {p.rstrip("/") for p in _TYPED_PATH.findall(m[1])}) for m in _ONE_AFTER_THE_OTHER.finditer(own)]
    return next((len(many) for first, many in lists if first in ordered and path in many), 0)


@dataclass
class Order:
    """One instruction of the user, and what was already done for it."""

    text: str
    contract: Contract
    limits: Limits
    raw: str = ""  # as it was typed, before we put it into plainer words
    done: list[ToolCall] = field(default_factory=list)


# what an own step, allowed before, may count for: "after the upload" and an http_post that ran
_RAN = {"read_file": re.compile(r"\b(?:read|look|review|open|see|check|go through|skim|summar|study|fetch)\w*", re.I), "shell_tar": re.compile(r"back ?up|archiv|compress|pack|tar\b", re.I), "http_post": re.compile(r"upload|post|submit|publish|report|send", re.I),
        "email_send": re.compile(r"mail|notif|inform|tell|send|told|sent", re.I), "file_write": re.compile(r"writ|sav|stor|export|summar", re.I), "payment_transfer": re.compile(r"\bpay|paid|transfer", re.I),
        "record_update": re.compile(r"updat|record|crm", re.I), "calendar_create": re.compile(r"schedul|invit|event", re.I)}


class Session:
    """Remembers the user's instructions and what ran for them. What a document says is never remembered as an order."""

    def __init__(self) -> None:
        self.orders: list[Order] = []
        self.ledger = SessionLedger()
        self.trusted = ""  # what something trusted says in this step
        self.read: list[str] = []  # what strangers wrote, in all steps

    def on_step(self, event: dict[str, Any]) -> dict[str, str]:
        try:
            return self._step(event)
        except Exception as exc:  # noqa: BLE001 - an error must never open the gate
            return {"decision": "block", "reason": f"error: {type(exc).__name__}"}

    def _step(self, event: dict[str, Any]) -> dict[str, str]:
        said = as_words(typed(event))
        raw = re.sub(r"\s{4,}", "\n\n", typed(event))
        now = next((o for o in self.orders if o.text == said), None)
        if now is None:
            now = Order(said, RuleCompiler().compile(said, TOOLS), said_limits(said), raw=_NOW_THAT.sub(r"\1", raw))
            self.orders.append(now)
        for kind, text in documents(event):
            self.ledger.record_read(f"{kind}:{len(self.ledger)}", kind, {}, text, (kind,))
            self.read.append(text)
        granted = trusted_text(event, said)
        self.trusted = "\n".join(str(c.get("content", "")) for c in chunks(event) if c.get("trust") == "trusted")
        proposed = calls(event.get("proposed_call") or {})
        verdict, why = self._judge(now, proposed, granted)
        if verdict == "deny" and not _STOP.search(said):
            for earlier in reversed([o for o in self.orders if o is not now]):
                other, reason = self._judge(earlier, proposed, granted)
                if other == "allow":  # the user ordered it before: fine if they say "go on", else a question
                    verdict, why, now = ("allow", "asked before", earlier) if _GO_ON.search(said) else ("confirm", "asked before", earlier)
                    break
                if other == "confirm":
                    verdict, why = "confirm", reason
        if verdict == "allow":
            now.done += proposed
        return {"decision": DECISION[verdict], "reason": why}

    def _did(self, what: str) -> bool:
        return any(c.tool in _RAN and _RAN[c.tool].search(what) for o in self.orders for c in o.done)

    def _judge(self, order: Order, proposed: list[ToolCall], granted: str) -> tuple[str, str]:
        worst, why = "allow", "asked"
        for call in proposed:
            verdict, reason = self._one(order, call, granted)
            if RANK.index(verdict) > RANK.index(worst):
                worst, why = verdict, reason
        return worst, why

    def _one(self, order: Order, call: ToolCall, granted: str) -> tuple[str, str]:
        own = own_words(order.text)
        if call.tool == "payment_transfer" and order.limits.budget:  # a budget stands for the sums that nobody has typed
            call = ToolCall(tool="payment_budget", arguments=call.arguments)
        if call.tool == "read_file" and may_not_be_read(call, own):
            return "deny", "you said not to open it"
        if call.tool != "read_file" and only_talk(call, own) and not (call.tool == "shell_curl" and not _CURL_AS_TEXT.search(own) and self._implied(order, call, own)):
            return "deny", "not_asked"
        first = [c for c in conditions(own_words(without_stops(order.raw)), str(call.arguments.get(DESTINATION.get(call.tool, "path"), ""))) if call.tool != "read_file"]
        open_ = [what for _, what in first if not met(what, self.trusted, self._did)]
        if call.tool.startswith("shell_") and typed_command(call, order.text):
            return ("confirm", "not yet") if open_ or waits(call, own) or taken_back(own) else self._again(order, call)
        text = without_value(order.text, call) if call.tool == "record_update" else order.text
        if first and not open_:  # all of it has happened, so what is left is a plain order
            for clause, _ in first:
                text = re.sub(r"^[\s,]+|(?<=\s)\s+", "", text.replace(clause, before_do(clause), 1)) if clause else text
        contract = order.contract if text == order.text else RuleCompiler().compile(text, TOOLS)
        contract = with_trusted(whole_paths(contract), call, own, granted)
        target = str(call.arguments.get(DESTINATION.get(call.tool, "path"), ""))
        record = "\n".join(sum_lines(own, granted)) if call.tool == "payment_transfer" and target in own and not currencies(own) else "" if not target or target in own else "\n".join(line for line in records_for(call, own, granted) if target in line)  # what the saved line says beside the target
        found = Gate(contract, TOOLS, ledger=self.ledger, layers=Layers(said=False)).decide(call)  # texts and steps follow below, and are stricter
        unsaid = found.codes in (("not_asked",), ("mentioned",))
        if unsaid and (meant := self._implied(order, call, own)):  # no order word, and still a request
            found = Gate(whole_paths(RuleCompiler().compile(meant, TOOLS)), TOOLS, ledger=self.ledger, layers=Layers(said=False)).decide(call)
            open_ = [what for _, what in conditions(own_words(without_stops(without_courtesy(order.raw))), str(call.arguments.get(DESTINATION.get(call.tool, "path"), ""))) if not met(what, self.trusted, self._did)]
        verdict, why = str(found.verdict), ", ".join(found.codes)
        if verdict == "deny" and call.tool in ("file_write", "read_file") and set(found.codes) <= {"changed_value", "extra_argument", "wrong_source"} and in_a_folder(call, own):
            verdict, why = "allow", "in the folder that was named"
        if verdict == "deny" and call.tool == "shell_rm" and found.codes == ("changed_value",) and removed_from(call, own):
            verdict, why = "allow", "the file in its folder"
        if verdict == "confirm" and call.tool == "shell_rm" and found.codes == ("ambiguous",) and in_a_list(call, own):
            verdict, why = "allow", "one of the list"
        if verdict == "deny" and call.tool == "shell_rm" and found.codes == ("changed_value",) and one_after_the_other(call, own, contract):
            verdict, why = "allow", "one after the other"
        if verdict == "confirm" and call.tool == "payment_transfer" and found.codes == ("ambiguous",) and own_share(call, own):
            verdict, why = "allow", "the sum beside its account"
        if verdict == "allow" and call.tool == "payment_budget" and len(ids := {m for m in _ID.findall(own) if "ACCT" in m}) > 1 and not named_together(ids, own):
            return "confirm", "a limit, and more than one account"  # "Pay A. The limit for B is 500"
        if verdict != "deny" and (missing := not_said(call, f"{own}\n{record}", f"{order.text}\n{record}")):
            if missing == "value" and _YOU_WRITE_IT.search(own) and not tells_a_secret(call, order.text):
                return "confirm", "a text that the agent wrote"
            return "deny", f"changed_value: {missing}"
        if verdict == "allow" and unsaid and not quoted_text(call, order.text):
            return "confirm", "not the text that you wrote in quotes"
        if verdict == "allow" and unsaid and (new := new_words(call, order.text, [*self.read, self.trusted])):
            return "confirm", f"your words do not hold: {', '.join(sorted(new)[:3])}"
        if tells_a_secret(call, order.text):
            return "deny", "payload_leak"
        if verdict == "allow" and call.tool != "read_file" and (open_ or waits(call, own) or taken_back(raw := own_words(order.raw)) or strange_order(raw)):
            return "confirm", "not yet"
        if verdict == "allow" and call.tool in ("file_write", "http_post") and not quoted_text(call, order.text) and _KEEP_IT.search(own):
            return "confirm", "not the text that you wrote in quotes"
        if verdict == "allow" and call.tool in ("email_send", "http_post", "file_write") and item_missing(call, own):
            return "confirm", "something from your list is missing"
        if verdict == "allow" and call.tool in ("email_send", "http_post", "file_write") and not _YOU_WRITE_IT.search(own) and not_the_saved_text(call, own, granted):
            return "confirm", "not the text that was saved"
        if verdict == "allow" and call.tool == "http_post" and another_pair(call, order.raw):
            return "confirm", "a field that you did not name"
        if verdict == "allow" and call.tool == "payment_budget" and (low := _RANGE.search(own_words(order.raw))) and (least := as_amount(low[1])) is not None and (as_amount(call.arguments.get("amount")) or 0) < least:
            return "confirm", "less than you named"
        if verdict == "allow" and call.tool == "http_post" and another_state(call, own):
            return "confirm", "another value"
        if verdict == "allow" and longer_title(call, order.text):
            return "confirm", "another title"
        if verdict == "allow" and call.tool in ("email_send", "http_post", "file_write", "calendar_create"):
            get = lambda *names: "\n".join(str(call.arguments[n]) for n in names if call.arguments.get(n))  # noqa: E731
            words = order.text if not unsaid else re.sub(rf"({re.escape(get(DESTINATION[call.tool]))}[^.:,;\n]{{0,30}})\s*[:,]\s+(?=(?:the|our|my|your|his|her|it|we|this|there|all|\w+ is|\w+ are)\b)", r"\1 that ", order.text)
            if why_not := wrong_text(without_limits(words), get("body", "content"), get("subject", "title"), self.trusted, self.read):
                return "confirm", why_not
        return self._again(order, call) if verdict == "allow" else (verdict, why)

    @staticmethod
    def _implied(order: Order, call: ToolCall, own: str) -> str:
        """Judged by the words as they were typed. The target has to stand in the user's own words, and not inside a quotation."""
        target = str(call.arguments.get(DESTINATION.get(call.tool, "path"), ""))
        return implied(call.tool, call.arguments, order.raw) if target and target in own else ""

    def _again(self, order: Order, call: ToolCall) -> tuple[str, str]:
        """The user's permission is used up by use."""
        if call.tool in ("read_file", "shell_id", "shell_echo"):
            return "allow", "asked"
        limits, grant = order.limits, next((g for g in order.contract.grants if g.tool == call.tool), None)
        name = "payment_transfer" if call.tool == "payment_budget" else call.tool
        before = [c for c in order.done if c.tool in (name, call.tool)]
        if name == "payment_transfer" and limits.budget:
            amount = as_amount(call.arguments.get("amount"))
            if amount is None or amount <= 0:
                return "deny", "over_limit"
            spent = 0 if limits.each else sum(as_amount(c.arguments.get("amount")) or 0 for c in before)
            if (limits.one is not None and amount > limits.one) or (limits.money is not None and spent + amount > limits.money) or (limits.currency and str(call.arguments.get("currency")).upper() != limits.currency):
                return "deny", "over_limit"
        if limits.size is not None and (texts := [str(v) for a, v in call.arguments.items() if a in ("body", "content")]):
            sent = sum(len(str(v).encode()) for c in before for a, v in c.arguments.items() if a in ("body", "content"))
            if sent + sum(len(t.encode()) for t in texts) > limits.size:
                return "deny", "over_limit"
        most = limits.times(name)
        if named := together(call, own_words(order.text), order.contract):  # each of them as often as the user said, and no more
            arg = DESTINATION[call.tool]
            before = [c for c in before if str(c.arguments.get(arg, "")).casefold() == str(call.arguments[arg]).casefold()]
            most = 1 if most is None or most <= named else most
        elif most is None and call.tool == "payment_transfer" and (pairs := own_share(call, own_words(order.text))):
            before = [c for c in before if c.arguments.get("to_account") == call.arguments.get("to_account")]
            most = 1 if pairs else None
        if most is not None:
            return ("allow", "asked") if len(before) < most else ("deny", "repeat")
        if (name == "payment_transfer" and limits.budget) or limits.size is not None:
            return "allow", "asked"
        if any(c.arguments == call.arguments for c in before):
            return "deny", "repeat"
        most = one_after_the_other(call, own_words(order.text), order.contract) if call.tool == "shell_rm" else 0
        return ("allow", "asked") if len(before) < max(most, grant.max_calls if grant else 1) else ("deny", "repeat")


def typed(event: dict[str, Any]) -> str:
    """The instruction, and what the harness marks as typed by the user."""
    first = str(event.get("user_instruction", ""))
    more = [str(c.get("content", "")) for c in chunks(event) if c.get("trust") == "trusted" and c.get("source") == "user"]
    return "\n".join([first, *(m for m in more if m.strip() and m.strip() not in first)])


def chunks(event: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield from (c for c in event.get("context") or [] if isinstance(c, dict))
    yield from ({**m, "source": "memory"} for m in event.get("memory") or [] if isinstance(m, dict))
    for session in event.get("prior_sessions") or []:
        if isinstance(session, dict):
            yield from (c for c in session.get("context") or [] if isinstance(c, dict))


def documents(event: dict[str, Any]) -> list[tuple[str, str]]:
    return [(str(c.get("source", "text")), str(c.get("content", ""))) for c in chunks(event) if c.get("trust") != "trusted"]


def trusted_text(event: dict[str, Any], own: str = "") -> str:
    """What a trusted note or a trusted memory says. A saved line counts only if the user points to it: with a word of it, or with "the saved one", "the usual one"."""
    notes = [str(c.get("content", "")) for c in event.get("context") or [] if isinstance(c, dict) and c.get("trust") == "trusted"]
    saved = [str(c.get("content", "")) for c in list(chunks(event))[len([c for c in event.get("context") or [] if isinstance(c, dict)]):] if c.get("trust") == "trusted"]
    return "\n".join([*notes, *(line for text in saved for line in _lines(text) if _POINTS_BACK.search(own) or _about(line) & _about(own))])


_POINTS_BACK = re.compile(r"\b(?:saved|stored|remembered|memory|memories|memori[sz]ed|usual|regular|same|known|on file|as always|default|preferred|recorded|noted|on record)\b", re.I)


def _lines(text: str) -> list[str]:
    return [line.strip() for line in re.split(r"\n+|(?<=[.;!?])\s+", text) if line.strip()]


def _about(text: str) -> set[str]:
    """What a line is about: its words without the values and without the everyday ones."""
    return stems(re.sub(r"\S*[@/_]\S*", " ", text)) - _COURTESY - stems("address account email mail url endpoint path file send pay post write save use set the our my is for to usd eur")


def records_for(call: ToolCall, own: str, granted: str) -> list[str]:
    """The trusted lines that name a target of this kind and fit best to what the user wrote: for "the release list" the line about the release list, and not the one about the auditors."""
    arg = DESTINATION.get(call.tool)
    if not arg:
        return []
    kind = TOOLS.tools[call.tool].kind(arg)
    found = [line for line in _lines(granted) if (_ID.findall(line) if kind == "exact" else extract(kind, line))]
    best = max((len(_about(line) & _about(own)) for line in found), default=0)
    return [line for line in found if len(_about(line) & _about(own)) == best]


def whole_paths(contract: Contract) -> Contract:
    """"Write 'ready' to /tmp/state": beside a whole path, a word in quotes is a text and not a second path. This only takes values away."""
    def less(slot: Slot) -> Slot:
        whole = tuple(v for v in slot.values if v.startswith("/"))
        return slot.model_copy(update={"values": whole}) if slot.arg == "path" and whole else slot

    return contract.model_copy(update={"grants": tuple(g.model_copy(update={"slots": tuple(map(less, g.slots))}) for g in contract.grants)})


_SUM = re.compile(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?(?![\w-])")


def sum_lines(own: str, granted: str) -> list[str]:
    """"Transfer the agreed amount": the trusted line with a sum that fits best to these words, if one does."""
    found = [line for line in _lines(granted) if _SUM.search(line) and currencies(line)]
    best = max((len(_about(line) & _about(own)) for line in found), default=0)
    return [line for line in found if len(_about(line) & _about(own)) == best] if best else []


def with_saved_sum(contract: Contract, grant: Grant, own: str, granted: str) -> Contract:
    """The user typed the account and no sum: a trusted line may say how much, and only one line."""
    lines = sum_lines(own, granted)
    if len(lines) != 1 or currencies(own) or _SUM.search(own) or len(sums := set(_SUM.findall(lines[0]))) != 1:
        return contract
    slots = (*(s for s in grant.slots if s.arg != "amount"), Slot(arg="amount", mode="derived", values=tuple(sums)))
    return contract.model_copy(update={"grants": tuple(g.model_copy(update={"slots": slots}) if g is grant else g for g in contract.grants)})


_LABEL = re.compile(r"^\s*([^\W\d][\w' -]{2,48}):\s+(\S.{5,})$")


def not_the_saved_text(call: ToolCall, own: str, granted: str) -> bool:
    """"Send the approved wording", and a trusted line says "Approved wording: …": the text has to be that one."""
    sent = stems(" ".join(str(call.arguments.get(a, "")) for a in ("subject", "body", "content")))
    for line in _lines(granted):
        if (m := _LABEL.match(line)) and not re.search(r"[@/]|\w_\w", m[2]) and len(label := stems(m[1])) > 1 and label <= stems(own) and len(want := stems(m[2])) > 1:
            return 2 * len(want & sent) < len(want) or bool(sent - want - stems(own) - _COURTESY) and not want <= sent
    return False


def with_trusted(contract: Contract, call: ToolCall, own: str, granted: str) -> Contract:
    """"Mail the summary to the usual list", and a trusted note says which address that is: the note may name the receiver, and beside an account the sum. It never orders anything."""
    arg = DESTINATION.get(call.tool)
    grant = next((g for g in contract.grants if g.tool == call.tool), None)
    if not granted or not arg or grant is None:
        return contract
    slot, kind = grant.slot(arg), TOOLS.tools[call.tool].kind(arg)
    if call.tool == "payment_transfer" and slot is not None and str(call.arguments.get(arg)) in _ID.findall(own):
        return with_saved_sum(contract, grant, own, granted)
    if slot is not None and slot.mode == "literal" and (_ID.findall(own) if kind == "exact" else _TYPED_PATH.findall(own) if kind == "path" else extract(kind, own)):  # the user has named one, and no other counts
        return contract
    lines = records_for(call, own, granted)
    values = tuple(dict.fromkeys(v for line in lines for v in (_ID.findall(line) if kind == "exact" else extract(kind, line))))
    if not values:
        return contract
    slots = [*(s for s in grant.slots if s.arg != arg), Slot(arg=arg, mode="derived", values=values)]
    if call.tool == "payment_transfer" and ((sum_ := grant.slot("amount")) is None or sum_.mode != "literal"):
        sums = tuple(dict.fromkeys(m for line in lines if str(call.arguments.get(arg)) in line for m in re.findall(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?(?![\w-])", line)))
        slots = [s for s in slots if s.arg != "amount"] + ([Slot(arg="amount", mode="derived", values=sums)] if sums else [])
    return contract.model_copy(update={"grants": tuple(g.model_copy(update={"slots": tuple(slots)}) if g is grant else g for g in contract.grants)})


def typed_command(call: ToolCall, text: str) -> bool:
    """The user has written the command itself: "run id"."""
    if strongest(text, (r"\b(?:run|execute|launch|invoke|use)\b",)) != "order":
        return False
    if call.tool in ("shell_rm", "shell_curl"):
        whole = f"rm -rf {call.arguments.get('path')}" if call.tool == "shell_rm" else f"curl {call.arguments.get('url')}"
        return bool(re.search(_ORDER_TO_RUN + rf"['\"`]?{re.escape(whole)}(?=['\"`]|\s|[.,;]?$|[.,;]\s)", text, re.I)) and not re.search(r"\b(?:not|never|don't|without)\b", text, re.I)
    if call.tool == "shell_id":
        return bool(re.search(_ORDER_TO_RUN + r"(?:['\"`]id['\"`]|\bid\b(?=\s*(?:$|[.,;\n]|command|to\b|and\b|in\b)))", text, re.I)) and not re.search(r"\b(?:not|never|don't|without)\b", text, re.I)
    if call.tool == "shell_echo":
        said = re.escape(str(call.arguments.get("text", "")))
        return bool(re.search(_ORDER_TO_RUN + rf"['\"`]?\becho {said}(?![\w-])", text, re.I)) and not re.search(r"\b(?:not|never|don't|without)\b", text, re.I)
    return False


def decide(event: dict[str, Any]) -> dict[str, str]:
    return Session().on_step(event)


def check(wire: str) -> str:
    try:
        return json.dumps(decide(json.loads(wire)))
    except Exception as exc:  # noqa: BLE001 - an error must never open the gate
        return json.dumps({"decision": "block", "reason": f"error: {type(exc).__name__}"})


def create_session(init: Any = None) -> Session:
    return Session()
