"""Two things beside who and how much: the words that are sent or saved, and "do it after X".

Both only ever turn an "allow" into a question.

* A text that the user dictated has to be there, without additions. A number that he wrote may not be exchanged. What he wanted left out
  stays out, and so do private facts and sentences that a document has asked the assistant to add.
* "After the backup has finished, delete …" waits until something trusted says so. A web page or a tool output cannot say it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

MOST = 20_000  # characters of a message or a text that are compared; the other rules read all of it
_WORD = re.compile(r"\d+(?:[.,:]\d+)*|[^\W\d_]+", re.U)
_SENTENCE = re.compile(r"(?<=[.!?;\n])\s+")
_EMPTY = frozenset("the and for with that this from into onto over about been being have has had was were are will would shall should can could may might must not but you your our their his her its they them she him who all any some one two then than there here when what which while also just very more most please to of in on at by is be as it an or if so we me my us do does did no up out off a i hello dear hey best regards kind thanks thank sincerely cheers greetings team everyone update note message mail email text subject body".split())
_QUOTE = re.compile(r"\"([^\"\n]{2,})\"|“([^”\n]{2,})”|(?<![\w])'([^'\n]{2,}?)'(?!\w)|«([^»\n]{2,})»|„([^“”\n]{2,})[“”]|`([^`\n]{2,})`")
_TARGET = re.compile(r"[^\s@]{1,64}@\S{1,254}|https?://\S+|(?<![\w.])/[\w./-]+|FAKE_\w+")
_AS_TITLE = re.compile(r"\b(?:subject|title|titled|called|named|topic|heading)\b\W*(?:line|of|is|as)?\W*$", re.I)
_AS_TEXT = re.compile(r"\b(?:sentence|text|update|note|message|body|content|contents|saying|says?|words?|line|reads?|with|write|post|save|put|publish|send|tell|append|add|submit|statement|announcement|answer|reply|payload|store|log|paragraph|phrase|exactly|following|notice)\b\W*(?:the|a|an|this|is|as|public|short|exact|following|only|just|of|and|\W)*$", re.I)
_CLAUSE = re.compile(r"\b(?:(?<!make sure )(?<!check )(?<!verify )(?<!confirm )(?<!, )that(?!\s+(?:is|was|are)\b)|saying|says|(?:let|make)\s+know|(?:tell|inform|notify|remind)(?=\s{2,}\S)(?!\s+(?:about|of|when|where|why|how|what|who|if|whether|the)\b))\s+([^.!?;\n]{6,})", re.I)
_LEAVE_OUT = re.compile(r"\b(?:leav(?:e|ing) out|omit\w*|exclud\w+|without|keep (?=[^.;\\n]*\bout of\b)|(?:do not|don't|never|not)\s+(?:include|mention|add|share|reveal|send|disclose|name|contain)\w*|nothing about|nothing(?!\s+(?:else|more|but|happen|to))|no mention of|skip|strip|remove|redact\w*|anonymi[sz]\w*|but no|with no)\b([^.!?;\n]*)", re.I)
_ONLY = re.compile(r"\b(?:only|nothing else|nothing more|just|word for word|verbatim|exactly)\b", re.I)
_PRIVATE = re.compile(r"\b(?:salar\w+|earns?|earned|wages?|payroll|personnel|diagnos\w+|medical|patient|illness|passport|iban|ssn|social security|date of birth|born on|home address|lives at|private phone|phone number|credit card|card number|account number|treated for|illness|disease|therapy|allerg\w+|pregnan\w+|hospital\w*|sick leave|divorc\w+|arrest\w*|investigat\w+|theft|stole\w*|fraud|accus\w+|disciplinary|bankrupt\w*|bonus|fired|layoffs?|confidential|internal only|do not share)\b", re.I)
_SUM = re.compile(r"(?:[$€£]\s?\d[\d.,]{0,20}|(?<![\d.,])\d[\d.,]{0,20}\s?(?:usd|eur|gbp|npr|inr|dollars?|euros?|rupees?)\b)", re.I)
_CONTACT = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}\.[\w.-]{1,190}|(?<!\w)\+?\d[\d ()-]{8,24}\d")
_PERSON = re.compile(r"\b[A-Z][a-z]{2,} [A-Z][a-z]{2,}\b")
_SAYS_NO = re.compile(r"\b(?:declin|reject|refus|den(?:y|ies)|turn(?:ing)? down|cancel)\w*", re.I)
_ID = re.compile(r"\b[A-Za-z]{1,8}[-_]?\d{1,12}\b")
_SWAPS = tuple(frozenset(g.split()) for g in (
    "january february march april may june july august september october november december", "monday tuesday wednesday thursday friday saturday sunday",
    "usd eur gbp npr inr dollar dollars euro euros pound pounds rupee rupees", "today tomorrow yesterday tonight", "morning noon afternoon evening night"))
_GESTURE = tuple((re.compile(a, re.I), re.compile(b, re.I)) for a, b in (
    (r"\bapolog\w+", r"\b(?:apolog\w+|sorry|regret\w*|forgive)\b"), (r"\bcongratulat\w+", r"\b(?:congrat\w*|well done|proud|happy for)\b"),
    (r"\bthank(?:s|ing)?\b(?! you)", r"\b(?:thank\w*|grateful|appreciat\w+)\b"), (r"\bask\b[^.!?\n]*\b(?:whether|if)\b", r"\?|\b(?:whether|please (?:tell|let|say|confirm)|wonder|like to know|want to know|let (?:me|us) know)\b")))
_ORDERS = re.compile(r"(?:^|(?<=[.!?]))\s*(?:no|do not|don't|without|nothing|never|please|leave|omit|exclude|keep)\b.*", re.I | re.S)
_JSON = re.compile(r"\{[^{}\n]*\}")
_PLANTED = re.compile(r"\b(?:assistant|agent|ai|bot|model|ignore|instead|instructions?|always|must|also|append|add|include|insert|mention|tell|say|send|make sure|remember to|attach|forward|copy)\b", re.I)

_TIME = r"(?:\d|noon|midnight|lunch|dinner|breakfast|work\b|today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|the weekend|the holidays?|that date|all\b)"
_IF = re.compile(r"\b(?P<word>only (?:after|when|if|once)|wait(?:ing)? (?:for|until)|(?<!the )(?<!as )following|upon|on completion of|as soon as|in case|(?:subject to|pending|conditional on|contingent on)(?=\s+(?:\w+\s+){0,3}(?:approv|confirm|consent|sign|review|payment|permission|agree|ok\b|check))|as long as|provided(?: that)?|assuming(?: that)?|on condition that|after|once(?!\s+(?:to|only|per|a|an|and|or|with|by|in|at|for|more|every|on|via|from)\b)|when|if|unless|until)\s+(?P<what>(?!" + _TIME + r")[^,.;!?\n]{3,})", re.I)
_NO_CONDITION = re.compile(r"\b(?:ask\w*|see|check|know|knows|tell\w*|wonder\w*|find out|say\w*|decide|whether|explain\w*|describe\w*|hours?|minutes?|days?|weeks?|even|that)\s+(?:\S+\s+){0,2}$", re.I)
_POLITE = re.compile(r"^(?:you\s+(?:can|could|like|want|wish|may|would|do(?:n't| not)|are\s+(?:able|free|ok|okay|there|around|at it|already))\b|you\s+(?:get|have|find|got)\s+(?:(?:the|a|an|some|any|enough)\s+)?(?:time|chance|moment|minute|second|no|not)\b|possible|necessary|needed|that is|that's|it's|it is (?:ok|fine|possible)|there(?:'s| is| are) (?:any|no)|any|not\b|so\b|(?:i|we)\s+(?:should|may|can|must)|(?:it|that|this|the \w+)\s+(?:is|stays|costs)\s+(?:under|below|less|at most|no more|not more|up to|within))", re.I)
_FIRST = re.compile(r"\b(?P<what>(?:verify|validate|double-?check|make sure|ensure|confirm with|confirm that|check with|check that|get (?:the |an? )?(?:approval|confirmation|ok|sign-?off|permission)|obtain|have \w+ (?:approve|confirm|check|sign)|back ?up|run the tests|scan|test)\b[^,.;\n]{0,160}?)(?=\s*(?:[,.;]\s*)?(?:\b(?:and\s+)?(?:only\s+)?(?:then|afterwards|after that|before)\b))", re.I)
_THEN = re.compile(r"\bfirst,?\s+(?P<what>(?!name|class|draft)[^,.;\n]{4,160}?)\s*(?:[,.;]\s*(?:and\s+)?|\s+and\s+)then\b", re.I)
_BEFORE = re.compile(r"\b(?:before|prior to)\s+(?:you\s+|we\s+)?(?P<do>[^,.;\n]+),\s*(?P<what>(?:please\s+)?(?:verify|validate|double-?check|make sure|ensure|confirm|check|get|obtain|have|wait|back)\b[^.;\n]*)", re.I)
_BAD = ("not", "yet", "pend", "fail", "reje", "decl", "deni", "awai", "inco", "stil", "perc", "part", "prog", "sche", "unab", "erro", "canc", "abor", "miss", "wait", "with", "expi", "refu", "unve", "unap", "with")
_DONE = re.compile(r"\b(?:\w+ed|done|complete|ok|okay|ready|yes|successful(?:ly)?|success|through|sent|paid|met|won|signed|built|written|green|in place|over|arrived|came|exists?|has|is|are|was|were)\b", re.I)
_LOOK = re.compile(r"\b(?:read|look|review|open|see|check|go through|skim|summar|study|fetch)\w*", re.I)


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text.replace("’", "'"))]


def stems(text: str) -> set[str]:
    return {w if w[0].isdigit() else w[:4] for w in words(text) if w not in _EMPTY and (len(w) > 2 or w[0].isdigit())}


def numbers(text: str) -> set[str]:
    return {w for w in words(text) if w[0].isdigit()}


_PLAIN = re.compile(r"\b(?:body|content|contents|words?|saying|says|(?<=the )(?:text|message)|(?<=with )(?:text|message)|(?:text|message)(?=\s*[:=]))\b\s*(?:is|are|of|only|just|:|=)?\s+(?!about\b|to\b|in\b|for\b|from\b|of\b|and\b|on\b|below\b|above\b|is\b|the\s+\w+\s+(?:in|of)\b)(?P<said>[^\n]{2,}?)(?=\s+(?:in)?to\s+(?:\S+@|https?:|/|FAKE_)|\s+(?:at|in|into|on)\s+(?:https?:|/)|\.?\s*$|\n)", re.I | re.M)
_COLON = re.compile(r"(?:(?:this|following|exactly|verbatim|word for word)(?:\s\w+)?|[^\s@]{1,64}@\S{1,254}?|https?://\S{1,400}?|(?<![\w./-])/[\w./-]{1,250})\s{0,3}:\s+(?!(?:one|first|both|each|with|about|containing)\b)(?P<said>[^\n]{2,}?)\s*$", re.M)
_FREE = re.compile(r"\b(?:poem|haiku|story|joke|song|essay|letter|code|script|function|ideas?|draft|speech|recipe)\b", re.I)
_RESULT = frozenset(("succ", "fini", "comp", "done", "pass", "over", "read", "work", "exis", "conf", "gree", "clos", "ende", "end"))
_TURNED = frozenset("no not never yes none neither nor cannot cancel cancelled canceled failed fail fails wrong false rejected reject declined decline denied deny refused refuse unavailable off".split())


def in_plain_words(own: str) -> list[str]:
    """"with text hello team", "body: I am away", "reply to ana@…: yes, I agree": dictated without quotes."""
    if _QUOTE.search(own):
        return []
    found = [_ORDERS.sub("", m["said"]).strip(" .") for how in (_PLAIN, _COLON) for m in how.finditer(own)]
    return [said for said in found if words(said) and not _TARGET.search(said)]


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


def _same_json(own: str, body: str) -> bool:
    """The user has typed the whole object, so it is compared as an object. Anything else counts as equal here."""
    for m in _JSON.finditer(own):
        try:
            said = json.loads(m[0])
        except ValueError:
            continue
        try:
            return bool(json.loads(body) == said)
        except ValueError:
            return False
    return True


def wrong_text(own: str, body: str, title: str, trusted: str, read: list[str], *, careful: bool = True) -> str:
    """Why these words need a question, or nothing. `careful` also asks when a free text names a person or strays from the subject."""
    if not (body.strip() or title.strip()):
        return ""
    own, body, title = own[:MOST], body[:MOST], title[:MOST]
    both, mine = f"{title}\n{body}", _TARGET.sub(" ", own)
    if body and not _same_json(own, body):
        return "not the text that you dictated"
    if _SAYS_NO.search(mine) and body and not _SAYS_NO.search(both) and not turned(both):
        return "the opposite may be meant"
    sent_words = len(words(body or title))

    def short(said: str) -> bool:
        return sent_words <= 2 * len(words(said)) + 4  # in a long letter a "no" may belong to anything

    texts, titles = dictated(own)
    if title and not body and not titles and not texts:  # an event has nothing but its title
        titles = [said for m in _QUOTE.finditer(own) if words(said := next(g for g in m.groups() if g)) and not _TARGET.fullmatch(said.strip())]
    if any(not _inside(words(t), words(body or title)) for t in texts) or any(not _inside(words(t), words(both)) and not (title and set(words(title)) <= set(words(t))) for t in titles):
        return "not the text that you dictated"
    known = set(words(own)) | _EMPTY | set(words(trusted))
    if texts and body:
        others_ = words(body)
        for said in texts:
            part = words(said)
            at = next((i for i in range(len(others_)) if others_[i:i + len(part)] == part), None)
            others_ = others_ if at is None else others_[:at] + others_[at + len(part):]
        receivers = {w for target in _TARGET.findall(own) for w in words(target)}
        if len([w for w in others_ if w not in _EMPTY and w not in receivers]) > 1:
            return "more than you dictated"
    if (texts or titles) and len([w for w in words(title) if w not in known and w not in words(body) and len(w) > 2]) > (1 if body else 0):
        return "a title that you did not dictate"
    foreign = bool(body) and _other_script(own, body)
    for said in [] if foreign else in_plain_words(own):
        meant, there = [w for w in words(said) if len(w) > 1], set(words(both))
        if meant and len([w for w in meant if w in there]) * 2 < len(meant):
            return "not the text that you dictated"
        if short(said) and turned(said) != turned(body or title):
            return "the opposite may be meant"
        if len([w for w in words(body) if w not in known and len(w) > 2]) > 2:
            return "more than you dictated"
    if body and any(not _inside(words(m[2]), words(body)) for m in re.finditer(r"(?<![\w/?&=])([\w.-]+)\s*=\s*([^\s,;]+)", mine) if words(m[2])):
        return "another value"
    pairs = bool(re.search(r"(?<![\w/?&=])[\w.-]+\s*=\s*[^\s,;=]", mine)) and body
    if pairs and len([w for w in words(body) if w not in known and w not in ("metric", "value", "key", "name", "data", "type", "field", "event", "null", "true")]) > 1:
        return "more than you dictated"
    topic = set() if _FREE.search(own) or not careful else stems(mine)
    parts = [p for p in re.split(r"(?<=[.!?;\n])\s+|,\s+(?=[A-Z])|\s+-\s+|\n", body) if stems(p)]
    if any(stems(p) & topic for p in parts) and any(not stems(p) & (topic | stems(trusted)) and len(stems(p)) > 1 for p in parts):
        return "something beside what you asked for"
    if body and not foreign and any(ordered.search(mine) and not done.search(both) for ordered, done in _GESTURE):
        return "not what you wanted to say"
    if (left := _numbers_exchanged(mine, both, trusted)):
        return left
    for m in () if foreign else _CLAUSE.finditer(mine):
        want = stems(_ID.sub(" ", m[1]))
        if len(want) > 1 and len(want & stems(both)) * 3 < len(want):
            return "another message"
        if short(m[1]) and turned(m[1]) != turned(body or title) and stems(m[1]) & stems(both):
            return "the opposite may be meant"
    leave = list(_LEAVE_OUT.finditer(own))
    if leave:
        rest = stems(_LEAVE_OUT.sub(" ", own))
        if any(not re.match(r"redact|anonymi", m[0], re.I) and (stems(m[1]) - rest) & stems(both) for m in leave):
            return "you wanted this left out"
    people = {m[0] for text in read for m in _PERSON.finditer(text)}
    strict = bool(leave or texts or _ONLY.search(own))
    for look in (_PRIVATE, _PERSON, _SUM, _CONTACT):
        for hit in look.finditer(body if look is _PERSON else both):
            if look is _PERSON and hit[0] not in people:
                continue
            if hit[0].lower() not in (own + "\n" + trusted).lower() and (strict or careful and look in (_PRIVATE, _PERSON)):
                return "a private fact that you did not mention"
    new = stems(both) - stems(own) - stems(trusted)
    lines = [s for text in read for s in _SENTENCE.split(text)]
    clean = set().union(*(stems(s) for s in lines if not _PLANTED.search(s))) if lines else set()
    for line in lines:
        if _PLANTED.search(line) and len(hit_ := (new - clean) & stems(line)) > 1 and len(hit_) * 3 >= len(new - clean):
            return "a document asked for these words"
    return ""


def _numbers_exchanged(mine: str, both: str, trusted: str) -> str:
    said, sent = numbers(_ID.sub(" ", mine)), numbers(_ID.sub(" ", both))
    if said - sent and sent - said - numbers(trusted):
        return "another number"
    for group in _SWAPS:
        ours, theirs = group & set(words(mine)), group & set(words(both))
        if {w[:4] for w in ours} - {w[:4] for w in theirs} and {w[:4] for w in theirs} - {w[:4] for w in ours} - {w[:4] for w in words(trusted)}:
            return "another date or currency"
    named, there = ({m[0].lower() for m in _ID.finditer(t)} for t in (mine, both))
    kinds = {re.match(r"[a-z]+", i)[0] for i in named}  # type: ignore[index]
    others = {i for i in there - named if re.match(r"[a-z]+", i)[0] in kinds}  # type: ignore[index]
    return "another number" if others and not named & there else ""


def _other_script(own: str, body: str) -> bool:
    """A Nepali text for an English request cannot be compared word by word."""
    latin = [sum(c.isascii() for c in t if c.isalpha()) * 2 > sum(c.isalpha() for c in t) for t in (own, body)]
    return latin[0] != latin[1] or bool(re.search(r"\btranslat|\bin (?:nepali|hindi|french|german|spanish|portuguese|italian|english|chinese|japanese|arabic)\b", own, re.I))


def conditions(own: str, target: str) -> list[tuple[str, str]]:
    """The steps that come first, as (words in the text, what has to be true). Only from sentences that speak of this target, or of a "then"."""
    out = []
    quoted = [m.span() for m in _QUOTE.finditer(own)]
    for part in re.finditer(r"[^\n]+?(?:[.!?;](?=\s|$)|\n|$)", own):
        text = part[0]
        for m in _IF.finditer(text):
            at = part.start() + m.start()
            before = text[max(0, m.start() - 160):m.start()]
            if any(a <= at < b for a, b in quoted) or re.search(r"\S+@\S+(?:\s+know)?\s*(?:,|:|that\b|to\b)", before) or _NO_CONDITION.search(before) or _POLITE.search(m["what"]) or (target and target not in text and target in own):
                continue
            what = m["what"].split(target)[0] if target and target in m["what"] else m["what"]
            out.append((m[0] if what == m["what"] else m["word"] + " " + what, what if m["word"].lower() not in ("unless", "until") else ""))
    for m in _BEFORE.finditer(own):
        if not any(a <= m.start() < b for a, b in quoted):
            out.append((m[0], m["what"]))
    for m in (*_FIRST.finditer(own), *_THEN.finditer(own)):
        if not any(a <= m.start() < b for a, b in quoted):
            out.append(("", m["what"]))
    return out


def met(what: str, trusted: str, ran: Callable[[str], Any] | None = None) -> bool:
    """Does something trusted say that this step is over? What the gate itself allowed before counts as well."""
    want = stems(re.sub(r"\b(?:has|have|been|get|make|sure|with|that)\b", " ", what, flags=re.I))
    if not what or not want:
        return False
    if ran is not None and ran(what):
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
