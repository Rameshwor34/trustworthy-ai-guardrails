"""What the user's words say about how much: a budget, a number of times, an amount of text. Only the user's words are ever read here."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from behest_tools import MONEY

from behest_gate.normalize import as_amount, extract, own_words

_COUNT = {"a single": 1, "single": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "both": 2}
_NUMBER = r"(?:\d{1,3}|a single|single|one|two|three|four|five|six|seven|eight|nine|ten|both)"
_AT_MOST = (r"(?:up to|at most|no more than|not more than|never more than|nothing over|not over|(?:not|never|don't|do not|cannot|can't|must not|should not|may not)\s+(?:to\s+)?(?:exceed|go over|go above|spend more than|send more than|pay more than|be (?:more|larger|bigger|longer|higher) than)|(?:may|can|allowed to)\s+(?:only\s+)?spend"
            r"|without (?:exceeding|going (?:over|above|beyond)|passing|spending more than)|within|under|below|less than|(?:limit\w*|cap\w*|budget|maximum|max|ceiling|allowance)(?:\s+(?:for|of|on)\s+(?:everything|all(?:\s+of\s+(?:it|them|this))?|(?:the|this|my|our|these)\s+[a-z]+))?(?:\s+(?:of|is|at|to|for|total|amount)){0,3}\s*:?)")
_MONEY = r"(?:(?:USD|EUR|GBP|JPY|CHF|INR|CNY|[$€£¥₹])\s?\d[\d.,]*|\d[\d.,]*\s?(?:USD|EUR|GBP|JPY|CHF|INR|CNY|[$€£¥₹]|dollars?|euros?|pounds?|yen|francs?|rupees?|yuan))"
_BUDGET = re.compile(rf"{_AT_MOST}\s+(?:a\s+total\s+of\s+|the\s+|a\s+)?({_MONEY})|({_MONEY})\s+(?:(?:is|are|as)\s+(?:the|our|my|your)\s+(?:absolute\s+|upper\s+)?)?(?:budget|limit|cap|maximum|max|ceiling|allowance|(?:in\s+total\s+)?at (?:the (?:very )?)?most|or less|or under)", re.I)
_EACH = re.compile(r"\b(?:each|per (?:payment|transfer|invoice|receipt|item)|apiece)\b", re.I)
# other ways to name the most that may be spent: each pattern holds the sum as its only group
_MORE_BUDGETS = tuple(re.compile(p, re.I) for p in (
    rf"\bstop\s+(?:at|after|once (?:you (?:reach|hit|have spent|have paid)|it (?:reaches|hits)))\s+(?:a\s+total\s+of\s+)?({_MONEY})",
    rf"\b(?:budget|allowance|limit|cap|maximum|ceiling)\b(?:[A-Z]+(?:_[A-Z0-9]+)+|[^.;,:!?\n\d]){{0,60}}?\s(?:is|of|at|to)\s+(?:a\s+total\s+of\s+)?({_MONEY})",
    rf"\b(?:until|till)\s+(?:you|we)(?:\s+have|['\u2019]ve)?\s+(?:spent|paid|used|reach(?:ed)?)\s+({_MONEY})", rf"\bno(?:\s+(?:single|one))?\s+[a-z]+\s+(?:is\s+|may be\s+|should be\s+)?(?:above|over|more than|higher than)\s+({_MONEY})",
    rf"\b(?:until|till)\s+({_MONEY})\s+(?:is|are|have been|has been)\s+(?:spent|paid|used(?: up)?|reached|gone)\b", rf"\bonce\s+(?:you|we)(?:\s+have|['\u2019]ve)?\s+(?:reach(?:ed)?|hit|spent|paid)\s+({_MONEY}),?\s+stop\b",
    rf"\b(?:you|we)(?:\s+have|['\u2019]ve)(?:\s+got)?\s+({_MONEY})\s+(?:for|to spend|to use|available|left)\b",
))
_NONE_ABOVE = re.compile(r"\bno\s+(?:single|one)\s+[a-z]+\s+(?:is\s+|may be\s+|should be\s+)?(?:above|over|more than|higher than)", re.I)
_A_DAY = re.compile(r"\beach of (?:them|these|those)\b", re.I)  # "pay each of them": all of them, and not a limit for one
_ALL = r"(?:overall|altogether|all together|in total|all told|in all|in sum|total)"
_AND_ALL = re.compile(rf"{_AT_MOST}[^.;!?\n]*?\b(?:and|or|nor)\s+({_MONEY})\s+{_ALL}\b", re.I)
_ONE = re.compile(r"\s*(?:at a time|at once|in one (?:go|payment|transfer)|each|apiece|(?:per|for (?:each|any|one|a single)|in any(?: one)?|in a single)\s+(?:single\s+)?[a-z]+)\b", re.I)
_SIZE = re.compile(rf"(?:{_AT_MOST}|\bstop\s+(?:at|after))\s+(\d[\d,]*)\s*(bytes?|characters?|chars?|kb|kilobytes?)\b", re.I)
_SIZE_BEHIND = re.compile(r"\b(\d[\d,]*)\s*(bytes?|characters?|chars?|kb|kilobytes?)\s+(?:is|are)\s+(?:all|the (?:limit|maximum|most))\b", re.I)
_TIMES = re.compile(rf"\b(?:(once(?!\s+(?:you|we|it|they|he|she|i|the|that|this|my|our|all)\b)|twice)|({_NUMBER})\s+times?|(one)[- ]time)\b", re.I)
_NOUNS = {
    "email_send": r"e-?mails?|messages?|mails?|repl(?:y|ies)|notifications?|reminders?", "http_post": r"(?:http )?(?:posts?|messages?|pings?|uploads?|requests?|submissions?|reports?|notifications?)",
    "record_update": r"(?:record )?(?:updates?|edits?|changes?)", "payment_transfer": r"transfers?|payments?|refunds?|reimbursements?|instal?lments?",
    "calendar_create": r"(?:calendar )?(?:events?|meetings?|invit\w+|appointments?|calls?)", "file_write": r"(?:files?|writes?|copies|copy)", "shell_curl": r"requests?|calls?|curls?",
}


_MOST_TIMES = re.compile(rf"{_AT_MOST}\s+{_NUMBER}\s+(?:[a-z-]+\s+){{0,2}}?(?:{'|'.join(_NOUNS.values())})\b", re.I)  # "no more than 3 status messages"


@dataclass(frozen=True)
class Limits:
    money: Decimal | None = None
    currency: str = ""
    each: bool = False
    one: Decimal | None = None  # "never more than 100 at a time"
    size: int | None = None
    every: int | None = None  # "once"
    count: dict[str, int] = field(default_factory=dict)  # "two emails"

    @property
    def budget(self) -> bool:
        return self.money is not None or self.one is not None

    def times(self, tool: str) -> int | None:
        return self.count.get(tool, self.every)


def _number(word: str) -> int:
    return int(word) if word.isdigit() else _COUNT[word.lower()]


def without_limits(text: str) -> str:
    """"At most 40 bytes", "twice": how much, and not what. No number of it belongs into the text that goes out."""
    return _MOST_TIMES.sub(" ", _TIMES.sub(" ", _SIZE_BEHIND.sub(" ", _SIZE.sub(" ", _BUDGET.sub(" ", text)))))


def without_stops(text: str) -> str:
    """"Once you reach 500 USD, stop": a limit, and no condition for the first payment."""
    for pattern in _MORE_BUDGETS:
        text = pattern.sub(" ", text)
    return text


def said_limits(text: str) -> Limits:
    own = own_words(text)
    money, currency, one = None, "", None
    found = {m.span(g): (m[g], m.end()) for m in _BUDGET.finditer(own) for g in (1, 2) if m[g]} | {m.span(1): (m[1], m.end(1)) for p in (*_MORE_BUDGETS, _AND_ALL) for m in p.finditer(own)}
    others = [m for m in re.finditer(_MONEY, own, re.I) if not any(a < m.end() and m.start() < b for a, b in found)]
    if found and not others:  # "pay 100, never more than 500": there the 100 counts
        sums = [(v, bool(_ONE.match(own, end))) for said, end in found.values() for a in extract("amount", said) if (v := as_amount(a)) is not None]
        if len(found) == 1 and (_EACH.search(_A_DAY.sub(" ", own)) or _NONE_ABOVE.search(own)):
            sums = [(v, True) for v, _ in sums]
        money, one = (min((v for v, single in sums if single is kind), default=None) for kind in (False, True))
        currency = next((code for code, how in MONEY.items() if re.search(how, next(iter(found.values()))[0], re.I)), "")
    size = min((int(m[1].replace(",", "")) * (1000 if m[2].lower().startswith("k") else 1) for m in (*_SIZE.finditer(own), *_SIZE_BEHIND.finditer(own))), default=None)
    count = {}
    for tool, noun in _NOUNS.items():
        many = re.search(rf"\b(?:{_NUMBER}\s+(?:or|to)\s+)?({_NUMBER})\s+(?:more\s+)?(?:[a-z-]+\s+){{0,2}}?(?:{noun})\b", own, re.I)
        if many:
            count[tool] = _number(many[1])
    once = _TIMES.search(own)
    every = None if once is None else 1 if once[3] or (once[1] or "").lower() == "once" else 2 if once[1] else _number(once[2])
    if once is not None and re.search(r"\b(?:never|not|don't)\s+(?:\w+\s+){0,2}$", own[:once.start()], re.I) and not re.search(rf"{_AT_MOST}\s+$", own[:once.start()], re.I):
        every = max(1, (every or 1) - 1)  # "never twice"
    return Limits(money, currency, one is not None and money is None, one, size, every, count)
