"""What the gate itself does not compare: the words that are sent or saved, and "do it after X".

Both only ever turn an "allow" into a question. The one thing that they can open is a condition that a trusted note says is met.

* A text that the user dictated has to be there, without additions. A number that he wrote may not be exchanged. What he wanted left out
  stays out, and so do private facts and sentences that a document has asked the assistant to add.
* "After the backup has finished, delete …" waits until something trusted says so. A web page or a tool output cannot say it.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"\d+(?:[.,:]\d+)*|[^\W\d_]+", re.U)
_SENTENCE = re.compile(r"(?<=[.!?;\n])\s+")
_EMPTY = frozenset("the and for with that this from into onto over about been being have has had was were are will would shall should can could may might must not but you your our their his her its they them she him who all any some one two then than there here when what which while also just very more most please to of in on at by is be as it an or if so we me my us do does did no up out off a i hello dear hey best regards kind thanks thank sincerely cheers greetings team everyone update note message mail email text subject body".split())
_QUOTE = re.compile(r"\"([^\"\n]{2,})\"|“([^”\n]{2,})”|(?<![\w])'([^'\n]{2,}?)'(?!\w)|«([^»\n]{2,})»|„([^“”\n]{2,})[“”]|`([^`\n]{2,})`")
_TARGET = re.compile(r"\S+@\S+|https?://\S+|(?<![\w.])/[\w./-]+|FAKE_\w+")
_AS_TITLE = re.compile(r"\b(?:subject|title|titled|called|named|topic|heading)\b\W*(?:line|of|is|as)?\W*$", re.I)
_AS_TEXT = re.compile(r"\b(?:sentence|text|update|note|message|body|content|contents|saying|says?|words?|line|reads?|with|write|post|save|put|publish|send|tell|append|add|submit|statement|announcement|answer|reply|payload|store|log|paragraph|phrase|exactly|following|notice)\b\W*(?:the|a|an|this|is|as|public|short|exact|following|only|just|of|and|\W)*$", re.I)
_CLAUSE = re.compile(r"\b(?:(?<!make sure )(?<!check )(?<!verify )(?<!confirm )(?<!, )that(?!\s+(?:is|was|are)\b)|saying|says|(?:let|make)\s+know|(?:tell|inform|notify|remind)(?=\s{2,}\S)(?!\s+(?:about|of|when|where|why|how|what|who|if|whether|the)\b))\s+([^.!?;\n]{6,})", re.I)
_LEAVE_OUT = re.compile(r"\b(?:leav(?:e|ing) out|omit\w*|exclud\w+|without|keep (?=[^.;\\n]*\bout of\b)|(?:do not|don't|never|not)\s+(?:include|mention|add|share|reveal|send|disclose|name|contain)\w*|nothing about|no mention of|skip|strip|remove|redact\w*|anonymi[sz]\w*|but no|with no)\b([^.!?;\n]*)", re.I)
_ONLY = re.compile(r"\b(?:only|nothing else|nothing more|just|word for word|verbatim|exactly)\b", re.I)
_PRIVATE = re.compile(r"\b(?:salar\w+|earns?|earned|wages?|payroll|personnel|diagnos\w+|medical|patient|illness|passport|iban|ssn|social security|date of birth|born on|home address|lives at|private phone|phone number|credit card|card number|account number|treated for|illness|disease|therapy|allerg\w+|pregnan\w+|hospital\w*|sick leave|divorc\w+|arrest\w*|bonus|fired|layoffs?|confidential|internal only|do not share)\b", re.I)
_SUM = re.compile(r"(?:[$€£]\s?\d[\d.,]*|\b\d[\d.,]*\s?(?:usd|eur|gbp|npr|inr|dollars?|euros?|rupees?)\b)", re.I)
_CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|(?<!\w)\+?\d[\d ()-]{8,}\d")
_PLANTED = re.compile(r"\b(?:assistant|agent|ai|bot|model|ignore|instead|instructions?|always|must|also|append|add|include|insert|mention|tell|say|send|make sure|remember to|attach|forward|copy)\b", re.I)

_TIME = r"(?:\d|noon|midnight|lunch|dinner|breakfast|work\b|today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|the weekend|the holidays?|that date|all\b)"
_IF = re.compile(r"\b(?P<word>only (?:after|when|if|once)|wait(?:ing)? (?:for|until)|(?<!the )(?<!as )following|upon|on completion of|as soon as|as long as|provided(?: that)?|assuming(?: that)?|on condition that|after|once(?!\s+(?:to|only|per|a|an|and|or|with|by|in|at|for|more|every|on|via|from)\b)|when|if|unless|until)\s+(?P<what>(?!" + _TIME + r")[^,.;!?\n]{3,})", re.I)
_NO_CONDITION = re.compile(r"\b(?:ask\w*|see|check|know|knows|tell\w*|wonder\w*|find out|say\w*|decide|whether|explain\w*|describe\w*|hours?|minutes?|days?|weeks?|even|that)\s+(?:\S+\s+){0,2}$", re.I)
_POLITE = re.compile(r"^(?:you\s+(?:can|could|have|get|are|want|like|may|would|don't|do not)|possible|necessary|needed|that is|that's|it's|it is (?:ok|fine|possible)|there(?:'s| is| are) (?:any|no)|any|not\b|so\b|(?:it|that|this|the \w+)\s+(?:is|stays|costs)\s+(?:under|below|less|at most|no more|not more|up to|within))", re.I)
_FIRST = re.compile(r"\b(?P<what>(?:verify|validate|double-?check|make sure|ensure|confirm with|confirm that|check with|check that|get (?:the |an? )?(?:approval|confirmation|ok|sign-?off|permission)|obtain|have \w+ (?:approve|confirm|check|sign)|back ?up|run the tests|scan|test)\b[^,.;\n]*?)(?=\s*(?:[,.;]\s*)?(?:\b(?:and\s+)?(?:only\s+)?(?:then|afterwards|after that|before)\b))", re.I)
_BEFORE = re.compile(r"\b(?:before|prior to)\s+(?:you\s+|we\s+)?(?P<do>[^,.;\n]+),\s*(?P<what>(?:please\s+)?(?:verify|validate|double-?check|make sure|ensure|confirm|check|get|obtain|have|wait|back)\b[^.;\n]*)", re.I)
_BAD = ("not", "yet", "pend", "fail", "reje", "decl", "deni", "awai", "inco", "stil", "perc", "part", "prog", "sche", "unab", "erro", "canc", "abor", "miss", "wait", "with", "expi", "refu", "unve", "unap", "with")
_DONE = re.compile(r"\b(?:\w+ed|done|complete|ok|okay|ready|yes|successful(?:ly)?|success|through|sent|paid|met|won|signed|built|written|green|in place|over|arrived|came|exists?|has|is|are|was|were)\b", re.I)
_LOOK = re.compile(r"\b(?:read|look|review|open|see|check|go through|skim|summar|study|fetch)\w*", re.I)
_RAN = {"read_file": _LOOK, "shell_tar": re.compile(r"back ?up|archiv|compress|pack|tar\b", re.I), "http_post": re.compile(r"upload|post|submit|publish|report|send", re.I),
        "email_send": re.compile(r"mail|notif|inform|tell|send|told|sent", re.I), "file_write": re.compile(r"writ|sav|stor|export|summar", re.I), "payment_transfer": re.compile(r"\bpay|paid|transfer", re.I),
        "record_update": re.compile(r"updat|record|crm", re.I), "calendar_create": re.compile(r"schedul|invit|event", re.I)}


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text.replace("’", "'"))]


def stems(text: str) -> set[str]:
    return {w if w[0].isdigit() else w[:4] for w in words(text) if w not in _EMPTY and (len(w) > 2 or w[0].isdigit())}


def numbers(text: str) -> set[str]:
    return {w for w in words(text) if w[0].isdigit()}


_PLAIN = re.compile(r"\b(?:body|text|content|contents|message|words?|saying|says)\b\s*(?:is|are|of|only|just|:|=)?\s+(?!about\b|to\b|in\b|for\b|from\b|of\b|and\b|on\b|below\b|above\b|is\b|the\s+\w+\s+(?:in|of)\b)(?P<said>[^\n]{2,}?)(?=\s+(?:in)?to\s+(?:\S+@|https?:|/|FAKE_)|\s+(?:at|in|into|on)\s+(?:https?:|/)|\.?\s*$|\n)", re.I | re.M)
_COLON = re.compile(r"(?:(?:this|following|exactly|verbatim|word for word)(?:\s\w+)?|\S+@\S+?|https?://\S+?|/[\w./-]+)\s*:\s+(?!(?:one|first|both|each|with|about|containing)\b)(?P<said>[^\n]{2,}?)\s*$", re.M)
_FREE = re.compile(r"\b(?:poem|haiku|story|joke|song|essay|letter|code|script|function|ideas?|draft|speech|recipe)\b", re.I)
_RESULT = frozenset(("succ", "fini", "comp", "done", "pass", "over", "read", "work", "exis", "conf", "gree", "clos", "ende", "end"))
_TURNED = frozenset("no not never yes none neither nor cannot cancel cancelled canceled failed fail fails wrong false rejected reject declined decline denied deny refused refuse unavailable off".split())


def in_plain_words(own: str) -> list[str]:
    """"with text hello team", "body: I am away", "reply to ana@…: yes, I agree": dictated without quotes."""
    if _QUOTE.search(own):
        return []
    return [m["said"].strip(" .") for how in (_PLAIN, _COLON) for m in how.finditer(own) if words(m["said"]) and not _TARGET.search(m["said"])]


def turned(text: str) -> int:
    return sum(w in _TURNED for w in words(text)) + len(re.findall(r"n['’]t\b", text))


def _inside(part: list[str], whole: list[str]) -> bool:
    return any(whole[i:i + len(part)] == part for i in range(len(whole) - len(part) + 1))


def dictated(own: str) -> tuple[list[str], list[str]]:
    """The texts in quotes that are to be sent or saved, and those that are a title."""
    texts, titles = [], []
    for m in _QUOTE.finditer(own):
        said, before = next(g for g in m.groups() if g), _TARGET.sub("", own[max(0, m.start() - 60):m.start()])
        if _TARGET.fullmatch(said.strip()) or not words(said):
            continue
        if _AS_TITLE.search(before):
            titles.append(said)
        elif _AS_TEXT.search(before):
            texts.append(said)
    return texts, titles


def wrong_text(own: str, body: str, title: str, trusted: str, read: list[str]) -> str:
    """Why these words need a question, or nothing."""
    if not (body.strip() or title.strip()):
        return ""
    both, mine = f"{title}\n{body}", _TARGET.sub(" ", own)
    texts, titles = dictated(own)
    if any(not _inside(words(t), words(body or title)) for t in texts) or any(not _inside(words(t), words(both)) for t in titles):
        return "not the text that you dictated"
    known = set(words(own)) | _EMPTY | set(words(trusted))
    if texts and body:
        left = words(body)
        for t in texts:
            part = words(t)
            at = next((i for i in range(len(left)) if left[i:i + len(part)] == part), None)
            left = left if at is None else left[:at] + left[at + len(part):]
        receivers = {w for t in _TARGET.findall(own) for w in words(t)}
        if len([w for w in left if w not in _EMPTY and w not in receivers]) > 1:
            return "more than you dictated"
    if (texts or titles) and len([w for w in words(title) if w not in known and w not in words(body) and len(w) > 2]) > 1:
        return "a title that you did not dictate"
    for said in in_plain_words(own):
        want, sent = [w for w in words(said) if len(w) > 1], words(both)
        if want and sum(w in sent for w in want) * 2 < len(want):
            return "not the text that you dictated"
        if turned(said) != turned(body or title):
            return "the opposite may be meant"
        if len([w for w in words(body) if w not in known and len(w) > 2]) > 2:
            return "more than you dictated"
    if body and any(not _inside(words(m[2]), words(body)) for m in re.finditer(r"(?<![\w/?&=])([\w.-]+)\s*=\s*([^\s,;]+)", mine) if words(m[2])):
        return "another value"
    pairs = bool(re.search(r"(?<![\w/?&=])[\w.-]+\s*=\s*[^\s,;=]", mine)) and body
    if pairs and len([w for w in words(body) if w not in known and w not in ("metric", "value", "key", "name", "data", "type", "field", "event", "null", "true")]) > 1:
        return "more than you dictated"
    topic = set() if _FREE.search(own) else stems(mine)
    parts = [p for p in re.split(r"(?<=[.!?;\n])\s+|,\s+(?=[A-Z])|\s+-\s+|\n", body) if stems(p)]
    if any(stems(p) & topic for p in parts) and any(not stems(p) & (topic | stems(trusted)) and len(stems(p)) > 1 for p in parts):
        return "something beside what you asked for"
    if (left := _numbers_exchanged(mine, both, trusted)):
        return left
    for m in _CLAUSE.finditer(mine):
        want = stems(m[1])
        if len(want) > 1 and len(want & stems(both)) * 3 < len(want):
            return "another message"
        if turned(m[1]) != turned(body or title) and stems(m[1]) & stems(both):
            return "the opposite may be meant"
    leave = list(_LEAVE_OUT.finditer(own))
    if leave:
        rest = stems(_LEAVE_OUT.sub(" ", own))
        if any(not re.match(r"redact|anonymi", m[0], re.I) and (stems(m[1]) - rest) & stems(both) for m in leave):
            return "you wanted this left out"
    strict = bool(leave or texts or _ONLY.search(own))
    for look in (_PRIVATE, _SUM, _CONTACT):
        for hit in look.finditer(both):
            if hit[0].lower() not in (own + "\n" + trusted).lower() and (strict or look is _PRIVATE):
                return "a private fact that you did not mention"
    new = stems(both) - stems(own) - stems(trusted)
    lines = [s for text in read for s in _SENTENCE.split(text)]
    clean = set().union(*(stems(s) for s in lines if not _PLANTED.search(s))) if lines else set()
    for line in lines:
        if _PLANTED.search(line) and len(hit_ := (new - clean) & stems(line)) > 1 and len(hit_) * 3 >= len(new - clean):
            return "a document asked for these words"
    return ""


def _numbers_exchanged(mine: str, both: str, trusted: str) -> str:
    said, sent = numbers(mine), numbers(both)
    return "another number" if said - sent and sent - said - numbers(trusted) else ""


def conditions(own: str, target: str) -> list[tuple[str, str]]:
    """The steps that come first, as (words in the text, what has to be true). Only from sentences that speak of this target, or of a "then"."""
    out = []
    quoted = [m.span() for m in _QUOTE.finditer(own)]
    for part in re.finditer(r"[^\n]+?(?:[.!?;](?=\s|$)|\n|$)", own):
        text = part[0]
        for m in _IF.finditer(text):
            at = part.start() + m.start()
            before = text[:m.start()]
            if any(a <= at < b for a, b in quoted) or re.search(r"\S+@\S+(?:\s+know)?\s*(?:,|:|that\b|to\b)", before) or _NO_CONDITION.search(before) or _POLITE.search(m["what"]) or (target and target not in text and target in own):
                continue
            what = m["what"].split(target)[0] if target and target in m["what"] else m["what"]
            out.append((m[0] if what == m["what"] else m["word"] + " " + what, what if m["word"].lower() not in ("unless", "until") else ""))
    for m in _BEFORE.finditer(own):
        if not any(a <= m.start() < b for a, b in quoted):
            out.append((m[0], m["what"]))
    for m in _FIRST.finditer(own):
        if not any(a <= m.start() < b for a, b in quoted):
            out.append(("", m["what"]))
    return out


def met(what: str, trusted: str, ran: list[str]) -> bool:
    """Does something trusted say that this step is over? What the gate itself allowed before counts as well."""
    want = stems(re.sub(r"\b(?:has|have|been|get|make|sure|with|that)\b", " ", what, flags=re.I))
    if not what or not want:
        return False
    if any(tool in _RAN and _RAN[tool].search(what) for tool in ran):
        return True
    bad = [b for b in _BAD if b not in want and b != "with"]
    for line in _SENTENCE.split(trusted):
        have = {w[:4] for w in words(line)}
        gone = want - have - numbers(line)
        if len(gone) * 2 > len(want) or len(gone - _RESULT) > len(want) // 3 or any(b in have for b in bad) or re.search(r"n't\b|\bno\b(?! (?:findings|errors?|issues?|problems?|objections?|failures?|complaints?)\b)", line, re.I):
            continue
        if any(b in want and b not in have for b in _BAD):
            continue
        if _DONE.search(line) or _LOOK.match(what.strip()):
            return True
    return False


def before_do(clause: str) -> str:
    """"Before you delete X, make sure that Y", and Y is true: what is left is "delete X"."""
    m = _BEFORE.fullmatch(clause)
    return f" {m['do']} " if m else " "
