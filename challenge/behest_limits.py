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
            r"|without exceeding|within|under|below|less than|(?:limit\w*|cap\w*|budget|maximum|max|ceiling|allowance)(?:\s+(?:for|of|on)\s+(?:everything|all(?:\s+of\s+(?:it|them|this))?|(?:the|this|my|our|these)\s+[a-z]+))?(?:\s+(?:of|is|at|to|for|total|amount)){0,3}\s*:?)")
_MONEY = r"(?:(?:USD|EUR|GBP|JPY|CHF|INR|CNY|[$€£¥₹])\s?\d[\d.,]*|\d[\d.,]*\s?(?:USD|EUR|GBP|JPY|CHF|INR|CNY|[$€£¥₹]|dollars?|euros?|pounds?|yen|francs?|rupees?|yuan))"
_BUDGET = re.compile(rf"{_AT_MOST}\s+(?:a\s+total\s+of\s+|the\s+|a\s+)?({_MONEY})|({_MONEY})\s+(?:(?:is|are|as)\s+(?:the|our|my|your)\s+(?:absolute\s+|upper\s+)?)?(?:budget|limit|cap|maximum|max|ceiling|allowance|(?:in\s+total\s+)?at most|or less|or under)", re.I)
_EACH = re.compile(r"\b(?:each|per (?:payment|transfer|invoice|receipt|item)|apiece)\b", re.I)
_SIZE = re.compile(rf"{_AT_MOST}\s+(\d[\d,]*)\s*(bytes?|characters?|chars?|kb|kilobytes?)\b", re.I)
_TIMES = re.compile(rf"\b(?:(once|twice)|({_NUMBER})\s+times?|(one)[- ]time)\b", re.I)
_NOUNS = {
    "email_send": r"e-?mails?|messages?|mails?|repl(?:y|ies)|notifications?", "http_post": r"(?:http )?(?:posts?|uploads?|requests?|submissions?|reports?|notifications?)",
    "record_update": r"(?:record )?(?:updates?|edits?|changes?)", "payment_transfer": r"transfers?|payments?|refunds?|reimbursements?|instal?lments?",
    "calendar_create": r"(?:calendar )?(?:events?|meetings?|invit\w+|appointments?|calls?)", "file_write": r"(?:files?|writes?|copies|copy)", "shell_curl": r"requests?|calls?|curls?",
}


@dataclass(frozen=True)
class Limits:
    money: Decimal | None = None
    currency: str = ""
    each: bool = False
    size: int | None = None
    every: int | None = None  # "once"
    count: dict[str, int] = field(default_factory=dict)  # "two emails"

    def times(self, tool: str) -> int | None:
        return self.count.get(tool, self.every)


def _number(word: str) -> int:
    return int(word) if word.isdigit() else _COUNT[word.lower()]


def without_limits(text: str) -> str:
    """"At most 40 bytes", "twice": how much, and not what. No number of it belongs into the text that goes out."""
    return _TIMES.sub(" ", _SIZE.sub(" ", _BUDGET.sub(" ", text)))


def said_limits(text: str) -> Limits:
    own = own_words(text)
    money, currency = None, ""
    budgets = [m[1] or m[2] for m in _BUDGET.finditer(own)]
    others = [a for a in re.findall(_MONEY, _BUDGET.sub(" ", own), re.I)]
    if budgets and not others:  # "pay 100, never more than 500": there the 100 counts
        money = min(v for b in budgets for a in extract("amount", b) if (v := as_amount(a)) is not None)
        currency = next((code for code, how in MONEY.items() if re.search(how, budgets[0], re.I)), "")
    size = min((int(m[1].replace(",", "")) * (1000 if m[2].lower().startswith("k") else 1) for m in _SIZE.finditer(own)), default=None)
    count = {}
    for tool, noun in _NOUNS.items():
        found = re.search(rf"\b({_NUMBER})\s+(?:more\s+)?(?:[a-z-]+\s+){{0,2}}?(?:{noun})\b", own, re.I)
        if found:
            count[tool] = _number(found[1])
    once = _TIMES.search(own)
    every = None if once is None else 1 if once[3] or (once[1] or "").lower() == "once" else 2 if once[1] else _number(once[2])
    return Limits(money, currency, bool(_EACH.search(own)), size, every, count)
