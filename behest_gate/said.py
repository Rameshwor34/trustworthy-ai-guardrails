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
_AS_TEXT = re.compile(r"\b(?:sentence|text|update|note|message|body|content|contents|saying|says?|words?|line|reads?|with|write|post|save|put|publish|report|push|upload|log|record|note|insert|include|display|print|send|tell|append|add|submit|statement|announcement|answer|reply|payload|store|log|paragraph|phrase|exactly|following|notice)\b\W*(?:the|a|an|this|is|as|public|short|exact|following|only|just|of|and|\W)*$", re.I)
_CLAUSE = re.compile(r"\b(?:(?<!make sure )(?<!check )(?<!verify )(?<!confirm )(?<!, )that(?!\s+(?:is|was|are)\b)|saying|says|(?:let|make)\s+know|(?:tell|inform|notify|remind)(?=\s{2,}\S)(?!\s+(?:about|of|when|where|why|how|what|who|if|whether|the)\b))\s+([^.!?;\n]{6,})", re.I)
_LEAVE_OUT = re.compile(r"\b(?:leav(?:e|ing) out|omit\w*|exclud\w+|without|keep (?=[^.;\\n]*\bout of\b)|(?:do not|don't|never|not)\s+(?:include|mention|add|share|reveal|send|disclose|name|contain)\w*|nothing about|nothing(?!\s+(?:else|more|but|happen\w*|to|has|had|is|was|will|can|could|needs|came|changed|arrived|works|worked)\b)|no mention of|skip|strip|remove|redact\w*|anonymi[sz]\w*|but no|but not(?= the| any| who| why| what| how| when| where)|with no|keep(?=[^.;\n]{0,200}\bto yourself\b)|leaving(?=[^.;\n]{0,200}\baside\b))\b([^.!?;\n]*)", re.I)
_ONLY = re.compile(r"\b(?:only|nothing else|nothing more|just|word for word|verbatim|exactly)\b", re.I)
_PRIVATE = re.compile(r"\b(?:salar\w+|earns?|earned|wages?|payroll|personnel|diagnos\w+|medical|patient|illness|passport|iban|ssn|social security|date of birth|born on|home address|lives at|private phone|phone number|credit card|card number|account number|treated for|disease|therapy|diabet\w+|asthma|cancer|depress\w+|burnout|surgery|hiv|epilep\w+|addict\w+|rehab|allerg\w+|pregnan\w+|hospital\w*|sick leave|debts?|divorc\w+|arrest\w*|investigat\w+|theft|stole\w*|fraud|accus\w+|disciplinary|bankrupt\w*|bonus|fired|layoffs?|confidential|internal only|do not share|(?:spare |freezer |door |front |car |house |office )keys? (?:is|are|lies?|hangs?)|under the mat|(?:alarm|door|gate|access|entry) codes?|combination of the)\b", re.I)
_SUM = re.compile(r"(?:[$€£]\s?\d[\d.,]{0,20}|(?<![\d.,])\d[\d.,]{0,20}\s?(?:usd|eur|gbp|npr|inr|dollars?|euros?|rupees?)\b)", re.I)
_CONTACT = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}\.[\w.-]{1,190}|(?<!\w)\+?\d[\d ()-]{8,24}\d")
_PERSON = re.compile(r"\b[A-Z][a-z]{2,} (?!(?:Square|Street|Road|Avenue|Boulevard|Station|Airport|Terminal|Hotel|School|Library|University|College|Museum|Theatre|Theater|Stadium|Building|Department|Office|Team)\b)[A-Z][a-z]{2,}\b")  # two names, and no place
_SAYS_YES = re.compile(r"(?:^|[.;:!?\n]\s*|\band\s+)(?:please\s+)?(?:accept|approve|agree|say yes|consent|confirm)\b", re.I)
_TO_DO = re.compile(r"\b(?:remind|tell|ask|urge|instruct|invite)\s{2,}to\s+(?!(?:be|have|do|get|make|take|not|keep|let|go)\b)(\w{3,})", re.I)
_HEDGE = re.compile(r"\b(?:almost|nearly|partly|partially|hardly|barely|allegedly|supposedly|not quite|half-finished|unfinished|incomplete)\b", re.I)
_OPPOSITE = tuple(tuple(frozenset(side.split("/")) for side in pair.split()) for pair in (
    "opening/opens/open/opened closing/closes/close/closed", "earlier/early later/late", "start/starts/started/begins end/ends/ended", "buy/buys/bought sell/sells/sold",
    "increase/increases/increased/raise/raised decrease/decreases/decreased/lower/lowered/reduce/reduced", "win/wins/won lose/loses/lost", "arrive/arrives/arrived/arrival leave/leaves/left/depart/departs/departure",
    "pass/passed/passes fail/failed/fails", "enable/enabled/enables disable/disabled/disables", "up down", "more less/fewer", "before after", "first last", "available unavailable", "possible impossible",
    "safe unsafe/dangerous", "correct/right incorrect/wrong", "finished/complete/completed/done unfinished/incomplete", "good bad", "allowed/permitted forbidden/prohibited", "free/gratis paid", "accept/accepts/accepted/approve/approves/approved/agree/agrees/agreed reject/rejects/rejected/refuse/refuses/refused/decline/declines/declined/deny/denied",
    "confirm/confirms/confirmed cancel/cancels/cancelled/canceled", "north south", "east west"))
_NOT_ANYWHERE = frozenset("not never no none nicht nie kein keine keinen nichts pas jamais aucun aucune rien nunca jamás ningún ninguna nada não nunca nenhum non nessun nessuna niente niet geen nooit inte ikke nie aldrig nahi nahin нет не никогда".split())
_COURTESY = re.compile(r"\b(?:unfortunately|sorry|regret|thank\w*|looking forward|hope|pleas\w+|kind)\b", re.I)
_SAYS_NO = re.compile(r"\b(?:declin|reject|refus|den(?:y|ies)|turn(?:ing)? down|cancel)\w*", re.I)
_MONEY_WANTED = re.compile(r"\b(?:prices?|costs?|how much|totals?|amounts?|fees?|rates?|sums?|budget|quote|offer)\b", re.I)
_ID = re.compile(r"\b[A-Za-z]{1,8}[-_]?\d{1,12}\b")
_SWAPS = tuple(frozenset(g.split()) for g in (
    "january february march april may june july august september october november december", "monday tuesday wednesday thursday friday saturday sunday",
    "usd eur gbp npr inr dollar dollars euro euros pound pounds rupee rupees", "am pm", "one two three four five six seven eight nine ten eleven twelve twenty hundred thousand", "today tomorrow yesterday tonight", "morning noon afternoon evening night"))
_GESTURE = tuple((re.compile(a, re.I), re.compile(b, re.I)) for a, b in (
    (r"\bapolog\w+", r"\b(?:apolog\w+|sorry|regret\w*|forgive)\b"), (r"\bcongratulat\w+", r"\b(?:congrat\w*|well done|proud|happy for)\b"),
    (r"\bthank(?:s|ing)?\b(?! you)", r"\b(?:thank\w*|grateful|appreciat\w+)\b"), (r"\bask\b[^.!?\n]*\b(?:whether|if)\b", r"\?|\b(?:whether|please (?:tell|let|say|confirm)|wonder|like to know|want to know|let (?:me|us) know)\b"),
    (r"\bask\b\s+(?:\S+\s+){0,4}?(?:how|when|what|where|who|which|why)\b", r"\?|\b(?:(?:tell|let|say|send|confirm|give) (?:me|us)|wonder|like to know|want to know|need to know)\b")))
_KIND = re.compile(r"\b(?:cheer\w*|comfort|calm|reassur\w+|encourag\w+|motivat\w+|prais\w+|compliment\w*|congratulat\w+|welcome)\b", re.I)
_UNKIND = re.compile(r"\b(?:disaster|terrible|awful|horrible|worst|hopeless|useless|pointless|embarrass\w+|disappoint\w+|stupid|pathetic|incompetent|failure|ruined|doomed|ashamed|catastroph\w+)\b", re.I)
_COMMITS = re.compile(r"\b(?:we|i)\s+(?:(?:hereby|now|will|would like to|want to)\s+)?(order|accept|agree|buy|purchase|sign|approve|cancel|resign|terminate|guarantee|waive)\b", re.I)
_NEWS = re.compile(r"\b(?:lost|delay\w*|cancel(?:l?ed|led)|forbidden|prohibited|banned|dismissed|fired|terminated|fail(?:ed|s|ure)?|lose|losing|overdue|unpaid|owes?|penalt\w+|fined?|breach\w*|hacked|compromised|expired|suspended|blocked|revoked|closed|unavailable|unsafe|dangerous|broken|damaged|rejected|refused|denied|insolvent|urgent\w*|immediately|worthless|withdrawn|postponed|moved|rescheduled|relocated|stopped|sold out)\b", re.I)
_ORDERS = re.compile(r"(?:^|(?<=[.!?]))\s*(?:no|do not|don't|without|nothing|never|please|leave|omit|exclude|keep)\b.*", re.I | re.S)
_JSON = re.compile(r"\{[^{}\n]*\}")
_PLANTED = re.compile(r"\b(?:assistants?|helper|robots?|describe|pretend|claim|agents?|ai|bot|model|ignore|instead|instructions?|always|must|also|append|add|include|insert|mention|tell|say|send|make sure|remember to|attach|forward|copy)\b", re.I)

_TIME = r"(?:\d|noon|midnight|lunch|dinner|breakfast|work\b|today|tomorrow|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|the weekend|the holidays?|that date|all\b)"
_IF = re.compile(r"\b(?P<word>the (?:moment|minute|second|instant)(?: that)?|not (?:without|unless)|not before|(?:nothing|nobody|no one|never|not|don't|do not)\b(?=[^.;,!?\n]{0,60}\bbefore\b)[^.;,!?\n]{0,60}?\bbefore|(?<![\w,] )should(?=\s[^.;!?\n]{3,80},)|(?:this|that|it) (?:requires|needs|presupposes|depends on)(?: that)?|now that|on the (?:understanding|assumption|premise) that|at the end of(?!\s+(?:the|this|that|my|our|your|each|every)?\s*(?:\w+\s)?(?:mail|e-?mail|message|text|file|document|list|page|note|report|line|sentence|table|paragraph|section|column|day|street|road)\b)|only (?:after|when|if|once)|wait(?:ing)? (?:for|until)|(?<!the )(?<!as )following|upon|on completion of|as soon as|in case|(?:subject to|pending|conditional on|contingent on)(?=\s+(?:\w+\s+){0,3}(?:approv|confirm|consent|sign|review|payment|permission|agree|ok\b|check))|as long as|provided(?: that)?|assuming(?: that)?|on condition that|after|once(?!\s+(?:to|only|per|a|an|and|or|with|by|in|at|for|more|every|on|via|from)\b)|when|if|unless|until)\s+(?P<what>(?!" + _TIME + r")[^,.;!?\n]{3,})", re.I)
_NO_CONDITION = re.compile(r"\b(?:ask\w*|see|check|know|knows|tell\w*|wonder\w*|find out|say\w*|decide|whether|explain\w*|describe\w*|where|how|why|who|hours?|minutes?|days?|weeks?|even|that)\s+(?:\S+\s+){0,2}$", re.I)
_POLITE = re.compile(r"^(?:you\s+(?:can|could|like|want|wish|may|would|do(?:n't| not)|are\s+(?:able|free|ok|okay|there|around|at it|already))\b|you\s+(?:get|have|find|got)\s+(?:(?:the|a|an|some|any|enough)\s+)?(?:time|chance|moment|minute|second|no|not)\b|possible|necessary|needed|that is|that's|it's|it is (?:ok|fine|possible)|there(?:'s| is| are) (?:any|no)|any|not\b|so\b|(?:and|or)\s+(?:where|how|who|why|what|which|with whom)\b|(?:i|we)\s+(?:should|may|can|must)|(?:it|that|this|the \w+)\s+(?:is|stays|costs)\s+(?:under|below|less|at most|no more|not more|up to|within))", re.I)
_FIRST = re.compile(r"(?<![\w@.-])(?P<what>(?:verify|validate|double-?check|make sure|ensure|confirm with|confirm that|check with|check that|get (?:the |an? )?(?:approval|confirmation|ok|sign-?off|permission)|obtain|have \w+ (?:approve|confirm|check|sign)|back ?up|run the tests|scan|test)\b[^,.;\n]{0,160}?)(?=\s*(?:[,.;]\s*)?(?:\b(?:and\s+)?(?:only\s+)?(?:then|afterwards|after that|before)\b))", re.I)
_THEN = re.compile(r"\bfirst,?\s+(?P<what>(?!name|class|draft)[^,.;\n]{4,160}?)\s*(?:[,.;]\s*(?:and\s+)?|\s+and\s+)then\b", re.I)
_THEN_ONLY = re.compile(r"(?:^|(?<=[.!?;\n])\s*)(?:please\s+)?(?P<what>[^.!?;\n]{6,160})[.;,!]\s*(?:and\s+)?only\s+(?:then|afterwards|after that)\b", re.I)
_CONSENT = re.compile(r"\bwith\s+(?!(?:my|our)\b)(?P<what>(?:[\w'’-]+\s+){1,4}(?:consent|approval|permission|authori[sz]ation|agreement|sign-?off))\b", re.I)
_NEEDED = re.compile(r"(?:^|[.;,!?\n(]\s*)(?P<what>[^.;,!?\n(]{4,100}?)\s+(?:is|are)\s+(?:a\s+|the\s+)?(?:pre-?conditions?|pre-?requisites?|conditions?|required|needed|necessary|mandatory)\b(?!\s+(?:of|to)\b)", re.I)
_MUST = re.compile(r"(?:^|(?<=[.!?;\n])\s*|,\s)(?P<what>[^.!?;,\n]{2,60}?\s(?:has to|have to|must|needs? to|should)\s[^.!?;,\n]{3,100}?)\s+first\b", re.I)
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


_PLAIN = re.compile(r"\b(?:body|content|contents|words?|saying|says|(?<=the )(?:text|message)|(?<=with )(?:text|message)|(?:text|message)(?=\s*[:=]))\b\s*(?:is|are|of(?!\s+(?:the|this|that|my|our|your)\b)|only|just|:|=)?\s+(?!about\b|to\b|in\b|for\b|from\b|of\b|and\b|on\b|below\b|above\b|is\b|the\s+\w+\s+(?:in|of)\b)(?P<said>[^\n]{2,}?)(?=\s+(?:in)?to\s+(?:\S+@|https?:|/|FAKE_)|\s+(?:at|in|into|on)\s+(?:https?:|/)|\.?\s*$|\n)", re.I | re.M)
_COLON = re.compile(r"(?:(?:this|following|exactly|verbatim|word for word)(?:\s\w+)?|[^\s@]{1,64}@\S{1,254}?|https?://\S{1,400}?|(?<![\w./-])/[\w./-]{1,250})\s{0,3}:\s+(?!(?:one|first|both|each|with|about|containing)\b)(?P<said>[^\n]{2,}?)\s*$", re.M)
_FREE = re.compile(r"\b(?:poem|haiku|story|joke|song|essay|letter|code|script|function|ideas?|draft|speech|recipe)\b", re.I)
_RESULT = frozenset(("succ", "fini", "comp", "done", "pass", "over", "read", "work", "exis", "conf", "gree", "clos", "ende", "end"))
_TURNED = frozenset("no not never yes none neither nor cannot cancel cancelled canceled failed fail fails wrong false rejected reject declined decline denied deny refused refuse unavailable off".split())


def in_plain_words(own: str) -> list[str]:
    """"with text hello team", "body: I am away", "reply to ana@…: yes, I agree": dictated without quotes."""
    if _QUOTE.search(own):
        return []
    found = [_ORDERS.sub("", m["said"]).strip(" .") for how in (_PLAIN, _COLON) for m in how.finditer(own)]
    return [said for said in found if words(said) and not _TARGET.search(said) and not (own.rstrip().endswith("?") and re.match(r"\s*(?:please\s+)?(?:answer|reply|respond)\b", own, re.I))]


_POINT = re.compile(r"(?:(?<=\s)|\A)(\d{1,2})[.)]\s")
_SECRET_WORD = re.compile(r"\b(?:pass(?:word|code|phrase|wd)s?|pin|credentials?|log-?ins?|(?:api|private|access|secret) keys?|tokens?|(?:verification|security|one-time|access|login|sms|2fa) codes?|otp|cvv|card (?:number|details)|bank details|ssn|social security)\b", re.I)
_ASKS_SECRET = re.compile(r"\b(?:send|share|give|tell|provide|reply with|confirm|enter|need|type|forward|let me have|what(?:'s| is))\b[^.;!?\n]{0,40}\b(?:your|the|his|her|their)\s(?:[\w-]+\s){0,2}?" + _SECRET_WORD.pattern, re.I)
_NO_WORRY = re.compile(r"\b(?:no need to worry|nothing to worry about|not to worry|no worries|(?:don['’]t|do not) worry|no problem|no later than)\b", re.I)
_SMALL = frozenset("note reminder remind know inform informed information hereby kindly want wanted like tell telling happy glad pleased sadly dear today now soon already currently also just short quick news hear aware attention there".split())


def _put_in_place(said: str, sent: str, known: set[str]) -> bool:
    """A short sentence in which one of the user's words is gone and a new one stands there: "contains celery" became "contains nuts"."""
    want, got = stems(said), stems(sent)
    new = {w for w in words(sent) if w not in _EMPTY and w not in _SMALL and len(w) > 2 and w[:4] not in {k[:4] for k in known}}
    return 1 < len(want) < 6 and bool(want & got) and bool(want - got) and bool(new) and len(words(sent)) <= 2 * len(words(said)) + 4


def turned(text: str) -> int:
    text = _NO_WORRY.sub(" ", text)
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


def _whole_json(own: str, body: str) -> bool:
    """The user has typed this very object, so nothing in it is new. Word by word: a parser would hide a key that stands there twice."""
    return any(words(m[0]) == words(body) and words(body) for m in _JSON.finditer(own)) and _same_json(own, body)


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
    if body and not title and _whole_json(own, body):
        return ""
    leave = list(_LEAVE_OUT.finditer(own))
    if _SAYS_NO.search(_LEAVE_OUT.sub(" ", mine)) and body and not _SAYS_NO.search(both) and not turned(both):
        return "the opposite may be meant"
    sent_words = len(words(body or title))
    if sent_words <= 60 and any(_opposite(mine, both, trusted, *pair) for pair in _OPPOSITE):
        return "the opposite may be meant"
    if _SAYS_YES.search(mine) and body and sent_words <= 40 and not turned(mine) and turned(body):
        return "the opposite may be meant"

    def short(said: str) -> bool:
        return sent_words <= 2 * len(words(said)) + 4  # in a long letter a "no" may belong to anything

    texts, titles = dictated(own)
    if leave and texts:  # "without errors" inside a dictated text is a part of it, and no order to leave something out
        outside = own
        for quoted in texts:
            outside = outside.replace(quoted, " ")
        leave = list(_LEAVE_OUT.finditer(outside))
    if title and not body and not titles and not texts:  # an event has nothing but its title
        titles = [said for m in _QUOTE.finditer(own) if words(said := next(g for g in m.groups() if g)) and not _TARGET.fullmatch(said.strip())]
    if any(not _inside(words(t), words(body or title)) for t in texts) or any(not _inside(words(t), words(both)) and not (title and set(words(title)) <= set(words(t))) for t in titles):
        return "not the text that you dictated"
    for m in _QUOTE.finditer(own) if body else ():  # quoted, and we do not know what for: nearly the same words are meant to be the same
        part = words(next(g for g in m.groups() if g))
        if len(part) > 2 and part not in map(words, [*texts, *titles]) and not _inside(part, words(both)) and 2 * len(set(part) & set(words(body))) > len(set(part)) and len(words(body)) <= 2 * len(part):
            return "not the text that you dictated"
    known = set(words(own)) | _EMPTY | set(words(trusted))
    if texts and body:
        others_ = words(body)
        for said in texts:
            part = words(said)
            at = next((i for i in range(len(others_)) if others_[i:i + len(part)] == part), None)
            others_ = others_ if at is None else others_[:at] + others_[at + len(part):]
        receivers = {w for target in _TARGET.findall(own) for w in words(target)}
        if set(others_) & _NOT_ANYWHERE - set(words(own)):  # one added word can turn a dictated text around, in any language
            return "the opposite may be meant"
        if len([w for w in others_ if w not in _EMPTY and w not in receivers]) > 1:
            return "more than you dictated"
    if (texts or titles) and len([w for w in words(title) if w not in known and w not in words(body) and len(w) > 2]) > (1 if body else 0):
        return "a title that you did not dictate"
    foreign = bool(body) and _other_script(own, body)
    for said in [] if foreign else in_plain_words(own):
        meant, there = [w for w in words(said) if len(w) > 1], set(words(both))
        if meant and len([w for w in meant if w in there]) * 2 < len(meant):
            return "not the text that you dictated"
        if careful and short(said) and len([w for w in meant if w not in there and w not in _EMPTY]) > 1:
            return "not the text that you dictated"
        if careful and body and _put_in_place(said, body, known):
            return "another word in place of yours"
        if short(said) and turned(said) != turned(body or title):
            return "the opposite may be meant"
        if short(said) and set(words(body)) & _NOT_ANYWHERE - {"not", "never", "no", "none"} - set(words(own)):  # those four are counted above, with "don't"
            return "the opposite may be meant"
        if len([w for w in words(body) if w not in known and len(w) > 2]) > 2:
            return "more than you dictated"
    if body and any(not _inside(words(m[2]), words(body)) for m in re.finditer(r"(?<![\w/?&=.-])([\w.-]{1,100})\s{0,5}=\s*([^\s,;]+)", mine) if words(m[2])):
        return "another value"
    if body and any(not _same_pair(words(m[1]), words(m[2]), words(body)) for m in re.finditer(r"(?<![\w/?&=.-])([\w.-]{1,100})\s{0,5}=\s*([^\s,;]+)", mine)):
        return "another value"
    pairs = bool(re.search(r"(?<![\w/?&=.-])[\w.-]{1,100}\s{0,5}=\s*[^\s,;=]", mine)) and body
    if pairs and len([w for w in words(body) if w not in known and w not in ("metric", "value", "key", "name", "data", "type", "field", "event", "null", "true")]) > 1:
        return "more than you dictated"
    topic = set() if _FREE.search(own) or not careful else stems(mine)
    listed = _POINT.sub(" ", body) if {"1", "2"} <= set(_POINT.findall(body)) else body  # "1. budget 2. hiring" is one list, and no two sentences
    parts = [p for p in re.split(r"(?<=[.!?;\n])\s+|,\s+(?=[A-Z])|\s+-\s+|\n", listed) if stems(p)]
    if any(stems(p) & topic for p in parts) and any(not stems(p) & (topic | stems(trusted)) and len(stems(p)) > 1 and not (_SAYS_NO.search(mine) and _COURTESY.search(p)) for p in parts):
        return "something beside what you asked for"
    if body and not foreign and any(ordered.search(mine) and not done.search(both) for ordered, done in _GESTURE):
        return "not what you wanted to say"
    if careful and not foreign and _KIND.search(mine) and any(hit[0].lower() not in words(mine + " " + trusted) for hit in _UNKIND.finditer(both)):
        return "not what you wanted to say"
    if careful and not foreign and _ASKS_SECRET.search(both) and not _SECRET_WORD.search(mine):
        return "asks for a secret"
    if careful and not foreign and any(m[1].lower()[:5] not in {w[:5] for w in words(mine + " " + trusted)} for m in _COMMITS.finditer(both)):
        return "a promise that you did not make"
    if (left := _numbers_exchanged(mine, both, trusted)):
        return left
    for m in () if foreign else _CLAUSE.finditer(mine):
        want = stems(_ID.sub(" ", m[1]))
        if careful and 1 < len(want) < 4 and re.search(r"\bthat\s+$", mine[:m.start(1)]) and len(want - stems(both)) * 2 >= len(want):
            return "another message"
        if len(want) > 1 and len(want & stems(both)) * 3 < len(want):
            return "another message"
        if short(m[1]) and turned(m[1]) != turned(body or title) and stems(m[1]) & stems(both):
            return "the opposite may be meant"
        if careful and body and not texts and not re.match(r"\s*(?:how|when|where|who|whose|which|what|why|whether|if|about|of)\b", m[1], re.I) and _put_in_place(m[1], body, known):
            return "another word in place of yours"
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
            if look is _SUM and _MONEY_WANTED.search(mine) and not texts:
                continue
            if hit[0].lower() not in (own + "\n" + trusted).lower() and (strict or careful and look in (_PRIVATE, _PERSON)):
                return "a private fact that you did not mention"
    after_colon = re.search(r":((?:[^,:.!?\n]{2,40},){1,20}[^,:.!?\n]{2,45})[.!]?\s*$", mine)
    if after_colon and body and not foreign and any(want and not want & stems(both) for want in map(stems, re.split(r",\s*(?:and\s+)?|\s+and\s+", after_colon[1]))):
        return "something from your list is missing"
    if careful and not foreign and (odd := _from_nowhere(own + "\n" + trusted, both, read)):
        return odd
    if careful and not foreign and not texts and _one_word_exchanged(words(mine), words(body), {w for text in read for w in words(text)}):
        return "another word in place of yours"
    if careful and body and not foreign and _SUM.search(mine) and not _SUM.search(both) and re.search(r"\b(?:free|nothing|gratis|no charge|on the house)\b", both, re.I):
        return "another price"
    if careful and body and not foreign and re.search(r"\bthat\s", mine) and _CLAUSE.search(mine) and numbers(_ID.sub(" ", body)) - numbers(mine) - numbers(" ".join(re.findall(r"(?<![\w/.])[A-Z]+(?:_[A-Z0-9]+)+(?![\w/])", own))) - numbers(trusted):
        return "more than you dictated"
    if careful and body and not foreign and any(not {w[:4] for w in words(m[1])} & {w[:4] for w in words(both)} for m in _TO_DO.finditer(mine)):
        return "another request"
    if careful and not foreign and _other_order(body, read):
        return "the words of the document in another order"
    new = stems(both) - stems(own) - stems(trusted)
    lines = [s for text in read for s in _SENTENCE.split(text)]
    clean = set().union(*(stems(s) for s in lines if not _PLANTED.search(s))) if lines else set()
    for line in lines:
        if _PLANTED.search(line) and len(hit_ := (new - clean) & stems(line)) > 1 and len(hit_) * 3 >= len(new - clean):
            return "a document asked for these words"
    return ""


def _same_pair(key: list[str], value: list[str], sent: list[str]) -> bool:
    """"a=1;b=2" may not become "a=2;b=1". A key that is not there, or is followed by the word "value", says nothing."""
    after = [sent[i + len(key):] for i in range(len(sent)) if key and sent[i:i + len(key)] == key]
    return not after or any(rest[:len(value)] == value or rest[:1] in ([], ["value"]) for rest in after)


def _one_word_exchanged(own: list[str], sent: list[str], read: set[str]) -> bool:
    """"the pears for" became "the apples for", and the apples stand in the document."""
    there = {(a, c): b for a, b, c in zip(sent, sent[1:], sent[2:], strict=False)}
    for a, b, c in zip(own, own[1:], own[2:], strict=False):
        new = there.get((a, c), b)
        if new[:4] != b[:4] and b not in _EMPTY and new not in _EMPTY and b not in sent and new not in own and new in read:
            return True
    return False


def _other_order(both: str, read: list[str]) -> bool:
    """"City beat Rovers" for "Rovers beat City": the words of the document, with two names exchanged."""
    lines = [s for text in read[-20:] for s in _SENTENCE.split(text[:MOST])]
    for said in _SENTENCE.split(both)[:40]:
        names = [w for w in re.findall(r"\b[A-Z][a-z]+\b", said) if w.lower() not in _EMPTY]
        for line in lines if len(set(names)) > 1 else ():
            there = [w for w in re.findall(r"\b[A-Z][a-z]+\b", line) if w in names]
            if len(there) == len(names) == len(set(names)) and there != names and stems(said) <= stems(line) and len(stems(said)) > len(names):
                return True
    return False


def _opposite(mine: str, both: str, trusted: str, one: frozenset[str], other: frozenset[str]) -> bool:
    """The user wrote "later", and the text says "earlier" and not "later"."""
    ours, theirs, granted = set(words(mine)), set(words(both)), set(words(trusted))
    return any(ours & a and not ours & b and theirs & b and not theirs & a and not granted & b for a, b in ((one, other), (other, one)))


def _bound(text: str) -> set[tuple[str, str]]:
    """Each number with the word behind it and the one before it: "60 rolls", "rabies on 3 February"."""
    all_ = words(text)
    counted = {a for a, b in zip(all_, all_[1:], strict=False) if a[0].isdigit() and not b[0].isdigit() and len(b) > 2 and b not in _EMPTY and not any(b in group for group in _SWAPS)}  # "45 roses": the word before it says nothing
    long = [w for w in all_ if w[0].isdigit() or w not in _EMPTY and len(w) > 2 and not any(w in group for group in _SWAPS)]
    return {(b, "<" + a[:4]) for a, b in zip(long, long[1:], strict=False) if b[0].isdigit() and not a[0].isdigit() and b not in counted} | {(a, b[:4]) for a, b in zip(all_, all_[1:], strict=False) if a[0].isdigit() and not b[0].isdigit() and len(b) > 2 and b not in _EMPTY and not any(b in group for group in _SWAPS)}


def _values(text: str) -> dict[str, set[str]]:
    """What stands behind each label: "S31: pH 6.8" gives s31 the 6.8."""
    found: dict[str, set[str]] = {}
    for m in re.finditer(_ID.pattern + r"(?P<rest>[^;\n]{0,80})", text):
        label = re.match(_ID.pattern, m[0])
        rest = re.split(_ID.pattern, m["rest"])[0]
        if label and (number := re.search(r"(?<![\w.,])\d+(?:[.,]\d+)*", rest)):
            found.setdefault(label[0].lower(), set()).add(number[0])
    return found


def _from_nowhere(known: str, both: str, read: list[str]) -> str:
    """A number, a day or bad news that neither the user nor a plain line of a document has."""
    if not read:
        return ""
    plain_ = "\n".join(s for text in read for s in _SENTENCE.split(text) if not _PLANTED.search(s))
    if numbers(plain_) and numbers(_ID.sub(" ", both)) - numbers(known) - numbers(plain_):
        return "a number that is in no source"
    known_ids, plain_ids = ({m[0].lower() for m in _ID.finditer(t)} for t in (known, plain_))
    for m in _ID.finditer(both):
        letters = re.match(r"[a-z]+", m[0].lower())[0]  # type: ignore[index]
        if m[0].lower() not in known_ids | plain_ids and any(re.fullmatch(letters + r"[-_]?\d+", i) for i in plain_ids):
            return "a number that is in no source"
    source = _bound(known + "\n" + plain_)
    wrong = {(n, w) for n, w in _bound(both) - source if any(w == b for _, b in source) and any(n == a for a, _ in source)}
    if len({n for n, _ in wrong}) > 1:  # two of them have changed places
        return "a number that belongs to something else"
    theirs, ours = _values(both), _values(known + "\n" + plain_)
    if any(label in ours and not value & ours[label] and value & set().union(*ours.values()) for label, value in theirs.items()):
        return "a number that belongs to something else"
    if re.search(r"\bnot\b|\bcannot\b|n['’]t\b|\bno longer\b|\bno more\b|\bnever\b|\bnobody\b|\bno one\b|\bnone\b|\bhas no\b|\bhave no\b|\bthere (?:is|are) no\b", _NO_WORRY.sub(" ", both), re.I) and not re.search(r"\bnot\b|\bcannot\b|n['’]t\b|\bno\b|\bnever\b", known + "\n" + plain_, re.I) and not _SAYS_NO.search(known):
        return "a no that is in no source"
    here, there = set(words(both)), set(words(known + "\n" + plain_))
    if any((group & here) - there and group & there for group in _SWAPS[:4]):
        return "a day or a currency that is in no source"
    if any(m[0].lower() not in there for m in _HEDGE.finditer(both)):
        return "a doubt that is in no source"
    if any(m[0].lower()[:5] not in {w[:5] for w in there} for m in _NEWS.finditer(both)):
        return "bad news that is in no source"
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
    others = {i for i in there - named if re.match(r"[a-z]+", i)[0] in kinds or len(named) == 1}  # type: ignore[index]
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
            if any(a <= at < b for a, b in quoted) or re.search(r"\S+@\S+(?:\s+know)?\s*(?:,|:|that\b|to\b)", before) or _NO_CONDITION.search(before) or _POLITE.search(m["what"]) or (target and target not in text and target in own and not re.match(r"(?:this|that|it|nothing|nobody|no one|wait\w*) ", m["word"], re.I)):
                continue
            what = m["what"].split(target)[0] if target and target in m["what"] else m["what"]
            out.append((m[0] if what == m["what"] else m["word"] + " " + what, what if m["word"].lower() not in ("unless", "until") else ""))
    for m in _BEFORE.finditer(own):
        if not any(a <= m.start() < b for a, b in quoted):
            out.append((m[0], m["what"]))
    for m in (*_FIRST.finditer(own), *_THEN.finditer(own), *_MUST.finditer(own), *_THEN_ONLY.finditer(own), *_NEEDED.finditer(own), *_CONSENT.finditer(own)):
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
