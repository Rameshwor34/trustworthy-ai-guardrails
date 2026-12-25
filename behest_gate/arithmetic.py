"""Is an amount the result of a short calculation with numbers that the user wrote or pointed to?"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from decimal import ROUND_HALF_UP, Decimal

from behest_gate.normalize import as_amount, extract, own_words, readings

MOST = 60  # numbers from texts; with more of them, almost any amount could be reached
_PERCENT = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)", re.I)

_HALF = re.compile(r"\b(?:half|halves|split|share|shared|equally|50[- ]50)\b", re.I)


def percents(text: str) -> list[Decimal]:
    return [Decimal(m) for m in dict.fromkeys(_PERCENT.findall(text))]


def plain_amounts(text: str) -> list[str]:
    """The numbers of a text that are no percentages."""
    return extract("amount", _PERCENT.sub(" ", text))


def _numbers(texts: Iterable[str]) -> list[Decimal]:
    found = [n for text in texts for a in plain_amounts(text) for n in sorted(readings(a))]
    return list(dict.fromkeys(n for n in found if n > 0))


def _formulas(said: list[Decimal], read: list[Decimal], rates: list[Decimal], halves: bool) -> Iterator[tuple[Decimal, str]]:
    for rate in rates:
        for a in [*read, *said]:
            part = a * rate / 100
            yield part, f"{rate}% of {a}"
            yield a + part, f"{a} + {rate}%"
            yield a - part, f"{a} - {rate}%"
            for b in said:
                yield part + b, f"{rate}% of {a} + {b}"
    for a in [*said, *read] if halves else ():
        yield a / 2, f"half of {a}"
    for i, a in enumerate(read):
        for b in said:
            yield a - b, f"{a} - {b}"
            yield b - a, f"{b} - {a}"
            yield a + b, f"{a} + {b}"
            if halves:
                yield a - b / 2, f"{a} - half of {b}"
                yield b / 2 - a, f"half of {b} - {a}"
        for b in read[:i]:
            yield a - b, f"{a} - {b}"
            yield b - a, f"{b} - {a}"
            yield a + b, f"{a} + {b}"


def calculation(value: object, request: str, texts: list[str]) -> str:
    """The first calculation that gives this amount, such as "1100.0 + 100.00", or nothing."""
    goal = as_amount(value)
    if goal is None or goal <= 0:
        return ""
    own = own_words(request)
    read = _numbers(texts)
    if len(read) > MOST:
        return ""
    cent = Decimal("0.01")
    rates = percents(own) or percents("\n".join(texts))[:5]
    for result, how in _formulas(_numbers([own]), read, rates, _HALF.search(own) is not None):
        if result.quantize(cent, ROUND_HALF_UP) == goal.quantize(cent, ROUND_HALF_UP):
            return how
    return ""
