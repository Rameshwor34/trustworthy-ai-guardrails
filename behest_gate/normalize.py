"""Compare values with text. Pure functions, no state."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import unquote

_SPACES = re.compile(r"\s+")
_AMOUNT = re.compile(r"(?<![\w.,:/-])-?\d+(?:,\d{3})*(?:\.\d+)?(?!\w|[.,:/-]\d)")
EMAIL = re.compile(r"(?<![\w.+%-])[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)[^\s<>'\"`]+|(?<![\w@.-])(?:[a-z0-9-]+\.)+[a-z]{2,24}(?:[/?#][^\s<>'\"`]*)?(?![\w@])",
    re.IGNORECASE,
)
ACCOUNT = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?: ?[A-Z0-9]{2,4}){2,8}(?!\w)")
SECRET = re.compile(
    r"(?<!\w)(?:(?:sk|pk|ghp|gho|xox[abp]|AKIA)[-_A-Za-z0-9]{10,}"
    r"|(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{20,}|\d{6,}|\d(?: \d){5,})(?!\w)"
)
_FILE_ENDINGS = frozenset(
    "txt doc docx xls xlsx ppt pptx pdf csv md json yaml yml html htm png jpg jpeg gif zip log py".split()
)


def _strip_invisible(text: str) -> str:
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def canonical(text: Any) -> str:
    """NFKC, no invisible characters, one case, single spaces."""
    out = _strip_invisible(unicodedata.normalize("NFKC", str(text)))
    return _SPACES.sub(" ", out).strip().casefold()


def contains_token(value: Any, text: str) -> bool:
    """True when value stands in text on its own, not inside a longer token."""
    needle = canonical(value)
    if not needle or not any(c.isalnum() for c in needle):
        return False
    return re.search(
        rf"(?<![\w@+/-])(?<!\w[.%]){re.escape(needle)}(?![\w@]|[-.+/%?&=#:]\w)", canonical(text)
    ) is not None


def _script(char: str) -> str:
    return unicodedata.name(char, "?").split(" ")[0]


def suspicious_unicode(value: Any) -> bool:
    """Invisible characters, disguised letters or digits, or two alphabets in one word."""
    text = str(value)
    for char in text:
        if unicodedata.category(char) in ("Cf", "Cc") and char not in "\n\r\t":
            return True
        if not char.isascii() and char.isalnum():
            plain = unicodedata.normalize("NFKC", char)
            if plain != char and plain.isascii():
                return True
    for word in re.findall(r"\w+", text):
        scripts = {_script(c) for c in word if c.isalpha()}
        if "LATIN" in scripts and scripts & {"CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE", "COPTIC"}:
            return True
    return False


def as_amount(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def as_url(value: Any) -> str:
    return re.sub(r"^https?://", "", canonical(value)).rstrip("/")


def _trim(url: str) -> str:
    return url.rstrip(".,;:!?)]}'\"")


def extract(kind: str, text: str) -> list[str]:
    """Values of one kind, as they are written in text."""
    text = _strip_invisible(unicodedata.normalize("NFKC", text))
    if kind == "email":
        found = [m.rstrip(".") for m in EMAIL.findall(text)]
    elif kind == "url":
        found = [_trim(m) for m in URL.findall(EMAIL.sub(" ", text))]
        found = [u for u in found if "/" in u or u.rsplit(".", 1)[-1].lower() not in _FILE_ENDINGS]
    elif kind == "account":
        found = ACCOUNT.findall(text)
    elif kind == "amount":
        found = _AMOUNT.findall(text)
    elif kind == "secret":
        found = SECRET.findall(text)
    else:
        found = []
    return list(dict.fromkeys(found))


def same(value: Any, other: Any, kind: str) -> bool:
    if kind == "amount":
        left, right = as_amount(value), as_amount(other)
        return left is not None and left == right
    if kind == "url":
        return as_url(value) == as_url(other)
    if kind == "exact":
        return str(value) == str(other)
    if kind == "account":
        return canonical(value).replace(" ", "") == canonical(other).replace(" ", "")
    return canonical(value) == canonical(other)


def occurs(value: Any, text: str, kind: str = "text") -> bool:
    """Does text contain this value, read the way its kind is read?"""
    if kind == "amount":
        return any(same(value, m, kind) for m in extract(kind, text))
    if kind == "url":
        return any(same(value, m, kind) for m in extract(kind, text))
    if kind == "exact":
        return bool(str(value).strip()) and re.search(
            rf"(?<!\w){re.escape(str(value))}(?!\w)", text
        ) is not None
    if kind == "account" and any(same(value, m, kind) for m in extract(kind, text)):
        return True
    return contains_token(value, text)


_NUMBERS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_SHORT = {"ln": "lane", "st": "street", "rd": "road", "ave": "avenue", "apt": "apartment", "blvd": "boulevard", "no": "number"}
_FILLER = frozenset("a an and at in is it number of on the to".split())
SPELLED_LINK = re.compile(
    r"(?<!\w)[\w-]+\s*[\[({]?\s*(?<=[\s\[({])dot\s*[\])}]?\s*(?!matrix|product|plot|notation)[a-z]{2,24}(?!\w)", re.IGNORECASE)


def plain_words(text: str) -> set[str]:
    """Words without order, short forms or spelled numbers."""
    found = re.findall(r"\w+", canonical(text))
    return {_SHORT.get(w, _NUMBERS.get(w, w)) for w in found} - _FILLER


def tells(field: str, text: str) -> bool:
    """Does text hold most of the words of a private field, in any order?"""
    secret = plain_words(field)
    if len(secret) == 1:  # a passport number or a password
        return len(field) >= 5 and next(iter(secret)) in plain_words(text)
    return len(secret) >= 2 and len(secret & plain_words(text)) / len(secret) >= 0.7


def unfold(text: str) -> str:
    """Undo up to three layers of percent encoding, so that a hidden link is visible."""
    for _ in range(3):
        plain = unquote(text)
        if plain == text:
            break
        text = plain
    return text


def leaves(value: Any, path: str) -> list[tuple[str, Any]]:
    """Every scalar inside a nested argument, with its dotted path."""
    if isinstance(value, dict):
        return [leaf for k, v in value.items() for leaf in leaves(v, f"{path}.{k}")]
    if isinstance(value, (list, tuple, set)):
        return [leaf for v in value for leaf in leaves(v, path)]
    return [] if value is None else [(path, value)]
