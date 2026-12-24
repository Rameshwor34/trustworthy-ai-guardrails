"""Did the user say this day and this time? "January 5th at 3 pm" and "2025-01-05 15:00" are the same."""

from __future__ import annotations

import re

from behest_gate.normalize import canonical

_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_NAMES = {name[:n]: i for i, name in enumerate(_MONTHS, 1) for n in {3, len(name)}} | {"sept": 9}
_MONTH = "|".join(sorted(_NAMES, key=len, reverse=True))
_ISO = re.compile(r"\s*(\d{4})-(\d{2})-(\d{2})(?:[t ](\d{2}):(\d{2})(?::\d{2})?)?\s*")
_DAY_MONTH = re.compile(rf"(?<!\w)(\d{{1,2}})(?:st|nd|rd|th)?(?:\s+of)?\s+({_MONTH})\b\.?,?(?:\s+(\d{{4}}))?")
_MONTH_DAY = re.compile(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?!\w|:\d)(?:,?\s+(\d{{4}}))?")
_NUMBERS = re.compile(r"(?<![\w-])(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_CLOCK = re.compile(r"(?<![\w:.-])(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\b|(?<![\w:.-])(\d{1,2}):(\d{2})(?![\w:])")


def _days(text: str) -> list[tuple[int | None, int, int]]:
    found = [(int(y) if y else None, _NAMES[m], int(d)) for d, m, y in _DAY_MONTH.findall(text)]
    found += [(int(y) if y else None, _NAMES[m], int(d)) for m, d, y in _MONTH_DAY.findall(text)]
    return found + [(int(y), int(m), int(d)) for y, m, d in _NUMBERS.findall(text)]


def _times(text: str) -> set[tuple[int, int]]:
    out = set()
    for hour, minute, half, hour24, minute24 in _CLOCK.findall(text):
        if half:
            out.add((int(hour) % 12 + (12 if half == "p" else 0), int(minute or 0)))
        else:
            out.add((int(hour24), int(minute24)))
    if re.search(r"\b(?:noon|midday)\b", text):
        out.add((12, 0))
    return out


def said(value: object, message: str) -> bool:
    """True if the message holds the day, and the time unless it is midnight. A year counts only if the user wrote one."""
    match = _ISO.fullmatch(canonical(value))
    if not match:
        return False
    year, month, day = (int(g) for g in match.groups()[:3])
    text = canonical(message)
    if not any(m == month and d == day and y in (None, year) for y, m, d in _days(text)):
        return False
    clock = (int(match[4]), int(match[5])) if match[4] else (0, 0)
    times = _times(text)
    return clock in times or (clock == (0, 0) and not times)
