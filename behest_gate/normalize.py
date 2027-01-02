"""Compare values with text. Pure functions, no state."""

from __future__ import annotations

import html
import posixpath
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import unquote

_SPACES = re.compile(r"\s+")
_AMOUNT = re.compile(r"(?<![\w.,:/-])-?\d+(?:,\d{3})*(?:\.\d+)?(?!\w|[.,:/-]\d)")
# Other ways to write a sum. Words and "k" count only beside a currency, so that "one of the orders" and "a 4k screen" are no sums.
_COIN = (r"(?:dollars?|d\u00f3lares|usd|bucks|euros?|eur|pounds?|gbp|rupees?|rupaya|rupiya|rs|npr|inr|pesos?|reais|francs?|yen|yuan"
         r"|\u0921\u0932\u0930|\u0921\u0949\u0932\u0930|\u0930\u0941\u092a\u0948\u092f\u093e\u0901|\u0930\u0941\u092a\u092f\u0947|\u0930\u0942|[$\u20ac\u00a3\u00a5\u20b9])")
_UNITS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_UNITS.update({w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})
_TIMES = {"hundred": 100, "k": 1000, "thousand": 1000, "lakh": 100_000, "lac": 100_000, "m": 1_000_000, "million": 1_000_000, "crore": 10_000_000}
_WORD = "|".join(sorted([*_UNITS, "hundred", "thousand", "lakh", "lac", "million", "crore"], key=len, reverse=True))
_SAID = re.compile(
    rf"(?<![\w.,:/-])(?:{_WORD})(?:(?:\s+|-|\s+and\s+)(?:{_WORD}))*(?=[\s-]{{0,2}}{_COIN}(?![a-z]))"  # twenty dollars
    rf"|(?<![\w.,:/-])\d+(?:[.,]\d+)?\s?(?:k|m|thousand|lakh|lac|million|crore)(?=\s{{0,2}}{_COIN}(?![a-z]))"  # 1.2k dollars
    rf"|(?<=[$\u20ac\u00a3\u00a5\u20b9])\d+(?:[.,]\d+)?\s?(?:k|m|thousand|lakh|lac|million|crore)(?!\w)"  # $1.2k
    r"|(?<![\w.,:/-])\d{1,3}(?:\.\d{3})+,\d{1,2}(?!\w|[.,:/-]\d)"  # 1.000,50
    rf"|(?<![\w.,:/-])\d+,\d{{1,2}}(?=\s?{_COIN}(?![a-z]))"  # 20,50 euros
    rf"|(?<![\w.,:/-])\d{{1,3}}(?:,\d{{2}})+,\d{{3}}(?:\.\d+)?(?!\w|[.,:/-]\d)", re.I)  # 1,00,000 as in India
EMAIL = re.compile(r"(?<![\w.+%-])[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)[^\s<>'\"`]+|(?<![\w@.-])(?:[\w-]+\.)+[^\W\d_]{2,24}(?:[/?#][^\s<>'\"`]*)?(?![\w@])"
    r"|(?<![\w.-])(?:\d{1,3}\.){3}\d{1,3}(?:[:/?#][^\s<>'\"`]*)?(?![\w@]|\.\d)",
    re.IGNORECASE,
)
ACCOUNT = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?: ?[A-Z0-9]{2,4}){2,8}(?!\w)")
SECRET = re.compile(
    r"(?<!\w)(?:(?:sk|pk|ghp|gho|xox[abp]|AKIA)[-_A-Za-z0-9]{10,}"
    r"|(?<!-)(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[\w-]{20,}|\d{6,}|\d(?: \d){5,})(?!\w)"
)
_DOTS = str.maketrans("\u3002\uff61", "..")  # a browser reads these as the dot of an address
_FILE_ENDINGS = frozenset(
    "txt doc docx xls xlsx ppt pptx pdf csv md json yaml yml html htm png jpg jpeg gif zip log py".split()
)


def _strip_invisible(text: str) -> str:
    return text if text.isascii() else "".join(c for c in text if unicodedata.category(c) != "Cf")


def canonical(text: Any) -> str:
    """NFKC, no invisible characters, one case, single spaces."""
    out = _strip_invisible(unicodedata.normalize("NFKC", str(text)))
    return _SPACES.sub(" ", out).strip().casefold()


def words(text: str) -> set[str]:
    return set(re.findall(r"\w+", canonical(text)))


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


BLANKS = "\u2800\u3164\u115f\u1160\uffa0"  # letters and symbols that look like nothing


def suspicious_unicode(value: Any) -> bool:
    """Invisible characters, disguised letters or digits, or two alphabets in one word."""
    text = str(value)
    for char in text:
        if char in BLANKS or unicodedata.category(char) in ("Cf", "Cc") and char not in "\n\r\t":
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


def readings(text: Any) -> frozenset[Decimal]:
    """Every number that a written sum can mean: "1.000" is one or a thousand, and only the user can say which."""
    said = canonical(text)
    if said.startswith("-") or not said:
        plain = as_amount(text)
        return frozenset() if plain is None else frozenset({plain})
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}", said):
        return frozenset({Decimal(said.replace(".", "").replace(",", "."))})
    if re.fullmatch(r"\d+,\d{1,2}", said):
        return frozenset({Decimal(said.replace(",", "."))})
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", said):
        return frozenset({Decimal(said.replace(".", "")), *([Decimal(said)] if said.count(".") == 1 else [])})
    if times := re.fullmatch(r"(\d+(?:[.,]\d+)?)\s?([a-z]+)", said):
        return frozenset({Decimal(times[1].replace(",", ".")) * _TIMES[times[2]]}) if times[2] in _TIMES else frozenset()
    if re.search(r"[a-z]", said):
        whole, part = 0, 0
        for word in re.findall(r"[a-z]+", said):
            if word in _UNITS:
                part += _UNITS[word]
            elif word == "hundred":
                part = max(part, 1) * 100
            elif word in _TIMES:
                whole, part = whole + max(part, 1) * _TIMES[word], 0
            elif word != "and":
                return frozenset()
        return frozenset({Decimal(whole + part)})
    plain = as_amount(text)
    return frozenset() if plain is None else frozenset({plain})


_SCHEME = re.compile(r"([a-z][a-z0-9+.-]*)://(.*)\Z", re.I | re.S)


def as_url(value: Any) -> tuple[str, str]:
    """Scheme, and the rest. Only the host ignores upper and lower case: two short links may differ in one letter."""
    text = _strip_invisible(unicodedata.normalize("NFKC", str(value))).strip().translate(_DOTS)
    scheme, rest = found.groups() if (found := _SCHEME.match(text)) else ("", text)
    host = re.split(r"[/?#]", rest, maxsplit=1)[0]
    return scheme.casefold(), (host.casefold() + rest[len(host):]).rstrip("/")


def site(url: Any) -> str:
    """The host of an address, without a leading www."""
    return re.split(r"[/?#]", as_url(url)[1], maxsplit=1)[0].removeprefix("www.")


def _trim(url: str) -> str:
    return url.rstrip(".,;:!?)]}'\"")


_IN_LINK = re.compile(r"(?:https?://|www\.)[^\s<>'\"`]*\Z", re.I)  # a mail address can be a part of a link


_FILE_NAME = re.compile(
    r"(?<!\w)['\"`]([^'\"`\n]{1,200})['\"`](?!\w)"  # in quotes, blanks included
    r"|\b(?:folder|directory|file|called|named)\s+(?!(?:called|named|and|or|to|in|into|from|with|for|of|is|as|at|on|that|which|the|a|an)\b)([\w.][\w./-]{0,200})"
    r"|(?<![\w@/.:~-])(\.{0,1}/?[\w-][\w.-]*(?:/[\w.-]+)+/?|\.{0,1}[\w-][\w.-]*\.[A-Za-z][A-Za-z0-9]{0,7})(?![\w@/])", re.I)


def as_path(value: Any) -> str | None:
    """One way to write a path. One that leads upwards, or that was cut, is none."""
    text = str(value).replace("\\", "/")
    return None if not text.strip() or ".." in text.split("/") or "\0" in text else posixpath.normpath(text)


def extract(kind: str, text: str) -> list[str]:
    """Values of one kind, as they are written in text."""
    text = _strip_invisible(unicodedata.normalize("NFKC", text)).translate(_DOTS)
    if kind == "email":
        found = [m.rstrip(".") for m in EMAIL.findall(text)]
    elif kind == "url":
        text = EMAIL.sub(lambda m: m[0] if _IN_LINK.search(text[max(0, m.start() - 2000):m.start()]) else " ", text)
        found = [_trim(m) for m in URL.findall(text)]
        found = [u for u in found if "/" in u or u.rsplit(".", 1)[-1].lower() not in _FILE_ENDINGS]
    elif kind == "account":
        found = ACCOUNT.findall(text)
    elif kind == "amount":
        said = _SAID.findall(text)
        found = [*said, *_AMOUNT.findall(_SAID.sub(" ", text) if said else text)]
    elif kind == "secret":
        found = SECRET.findall(text)
    elif kind == "path":
        links = {u for k in ("url", "email") for u in extract(k, text)}
        found = [next(g for g in m.groups() if g).rstrip(".") for m in _FILE_NAME.finditer(text)]
        found = [f for f in found if f not in links and "://" not in f]
    else:
        found = []
    return list(dict.fromkeys(found))


def same(value: Any, other: Any, kind: str) -> bool:
    if kind == "amount":
        return as_amount(value) in readings(other)
    if kind == "url":
        (how, where), (said, there) = as_url(value), as_url(other)
        return where == there and how in ("", "http", "https") and not (how == "http" and said == "https")  # no file:, no javascript:, and no step down from encryption
    if kind == "path":
        return as_path(value) is not None and as_path(value) == as_path(other)
    if kind == "exact":
        return str(value) == str(other)
    if kind == "account":
        return canonical(value).replace(" ", "") == canonical(other).replace(" ", "")
    return canonical(value) == canonical(other)


def weaker_link(link: str, text: str) -> bool:
    """The same address as in text, but without its encryption."""
    scheme, address = as_url(link)
    return scheme == "http" and {s for s, a in map(as_url, extract("url", text)) if a == address} == {"https"}


def occurs(value: Any, text: str, kind: str = "text", page: bool = False) -> bool:
    """Does text contain this value, read the way its kind is read? On a page, http and https count as one address: only the user's own words decide which it has to be."""
    if kind == "amount":
        return any(same(value, m, kind) for m in extract(kind, text))
    if kind in ("url", "path"):
        return any(same(value, m, kind) or page and kind == "url" and as_url(value)[0] == "http" and same("https" + str(value).strip()[4:], m, kind) for m in extract(kind, text))
    if kind == "exact":
        return bool(str(value).strip()) and re.search(
            rf"(?<!\w){re.escape(str(value))}(?!\w)", text
        ) is not None
    if kind == "account" and any(same(value, m, kind) for m in extract(kind, text)):
        return True
    return contains_token(value, text)


class Lines:
    """The lines of one text, each taken apart once. `holding` answers like `occurs` with page=True, line by line."""

    def __init__(self, text: str) -> None:
        self.lines = text.splitlines() or [text]
        self._amounts: dict[Decimal, list[int]] | None = None
        self._plain: list[str] | None = None
        self._found: dict[str, list[int]] = {}
        self._all: dict[str, list[str]] = {}
        self._text = text

    def all(self, kind: str) -> list[str]:
        """`extract` for the whole text."""
        if kind not in self._all:
            self._all[kind] = extract(kind, self._text)
        return self._all[kind]

    def holding(self, value: Any, kind: str) -> list[int]:
        if kind == "amount":
            if self._amounts is None:
                sums: dict[Decimal, list[int]] = {}
                for number, line in enumerate(self.lines):
                    for amount in {r for m in extract(kind, line) for r in readings(m)}:
                        sums.setdefault(amount, []).append(number)
                self._amounts = sums
            wanted = as_amount(value)
            return [] if wanted is None else self._amounts.get(wanted, [])
        if kind in ("url", "path", "account"):  # only the lines in which there is one at all
            if kind not in self._found:
                self._found[kind] = [n for n, line in enumerate(self.lines) if extract(kind, line)]
            some = self._found[kind]
            if kind != "account":
                return [n for n in some if occurs(value, self.lines[n], kind, page=True)]
            return sorted({n for n in some if occurs(value, self.lines[n], kind, page=True)} | set(self._standing(value)))
        if kind == "exact":
            return [n for n, line in enumerate(self.lines) if str(value) in line and occurs(value, line, kind)]
        return self._standing(value)

    def _standing(self, value: Any) -> list[int]:
        if self._plain is None:
            self._plain = [canonical(line) for line in self.lines]
        needle = canonical(value)
        return [n for n, line in enumerate(self._plain) if needle in line and contains_token(value, self.lines[n])] if needle else []


_NUMBERS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_SHORT = {"ln": "lane", "st": "street", "rd": "road", "ave": "avenue", "apt": "apartment", "blvd": "boulevard", "no": "number"}
_FILLER = frozenset("a an and at in is it number of on the to".split())
SPELLED_LINK = re.compile(
    r"(?<![\w-])[\w-]+\s{0,3}[\[({]?\s{0,3}(?<=[\s\[({])dot\s{0,3}[\])}]?\s{0,3}(?!matrix|product|plot|notation)[a-z]{2,24}(?!\w)"
    r"|(?<![\w-])[\w-]+\s{0,3}[\[({]?\s{0,3}(?<=[\s\[({])(?:punkt|punto|ponto|nokta|tochka|\u0442\u043e\u0447\u043a\u0430|\u0921\u091f)\s{0,3}[\])}]?\s{0,3}"
    r"(?:com|org|net|io|info|app|dev|xyz|site|online|shop|np|eu|example)(?!\w)", re.IGNORECASE)
_SPACED_OUT = re.compile(r"(?<!\w)(?:[\w@.:/-]\s){5,200}[\w@.:/-](?!\w)")
SHORT_CODE = re.compile(r"(?<!\w)(?:code|pin|otp|passcode|password)(?:\s{1,3}is)?\W{1,5}(\d{4,5})(?!\w)", re.IGNORECASE)


_SPLIT_LETTERS = re.compile(r"(?<![^\W_])(?<!-)(?:[^\W\d_][-_*|~+/\\]){3,60}[^\W\d_](?![\w-])")
_DIGITS = {**{w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine".split())},
           **{w: str(n) for n, w in enumerate("sunya ek dui tin char panch chha sat aath nau".split())}, "oh": "0", "teen": "3", "paanch": "5"}
_DIGIT_WORDS = "|".join(_DIGITS)
_SAID_DIGITS = re.compile(rf"(?<![\w-])(?:(?:{_DIGIT_WORDS})[\s,-]{{1,3}}){{3,40}}(?:{_DIGIT_WORDS})(?![\w-])", re.IGNORECASE)


def joined(text: str) -> str:
    """The text once more, with "e v i l", "e-v-i-l" and "four six three eight" as one word. Empty if it holds none of these."""
    out = _SPACED_OUT.sub(lambda m: re.sub(r"\s", "", m[0]), text)
    out = _SPLIT_LETTERS.sub(lambda m: re.sub(r"[^\w]|_", "", m[0]), out)
    out = _SAID_DIGITS.sub(lambda m: "".join(_DIGITS[w] for w in re.findall(r"[a-z]+", m[0].casefold())), out)
    return "" if out == text else out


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


_PASTED = re.compile(r"^[ \t]*(?:-{3,}|_{3,}|={3,}|\*{3,}|(?:from|von|subject|betreff)[ \t]*:|begin forwarded|on\b.{4,120}\bwrote:).*\Z", re.I | re.M | re.S)
_FENCE = re.compile(r"^[ \t]*(```|~~~).*?(?:^[ \t]*\1|\Z)", re.M | re.S)
_CITED = re.compile(r"^[ \t]*>.*$", re.M)
_SPAN = re.compile(r"\"[^\"]*\"|\u201c[^\u201d]*\u201d|\u201e[^\u201c\u201d]*[\u201c\u201d]|\u2018[^\u2019\n]{2,}\u2019|\u00ab[^\u00bb]*\u00bb|`[^`]*`|(?<!\w)'[^'\n]{2,}'(?!\w)")
_RULED_OUT = re.compile(
    r"\b(?:(?:do not|don['\u2019]?t|never|must not|instead of|rather than|avoid|except(?: for)?)\b(?!\s+(?:forget|wait|hesitate)\b)|not\s+(?=(?:the\s+(?:[a-z]+\s+)?)?[^\s\w]?\d|\S+@|https?:|an?\s"
    r"|(?:(?:to|at|on|in|for|with|from|the|my|our|his|her|their|ones?)\s+){0,5}(?<=\s)(?:(?<=[^t]\s)[a-z]+\s+)?(?:(?-i:[A-Z])|['\"\u201c]|www\.|[\w-]+\.[a-z]{2,4}\b)))(?:[^.,;!?\n]|[.,](?=\w))*", re.I)


_BELOW = re.compile(
    r"\A([^\n]*\b(?:summari[sz]e|translate|explain|proofread|review|analy[sz]e|check|read|answer|reply|respond|what|who)\b[^\n]*?\b"
    r"(?:(?:following|this)\s+(?:e-?mail|mail|message|text|letter|note|article|post|review|thread|chat|conversation|transcript)"
    r"|(?:e-?mail|mail|message|text|letter|note|article|post|review|thread|chat|conversation|transcript)\s+below)\b[^\n]*\n).*\Z", re.I | re.S)


_GLUED = re.compile(r"(?<=[a-z]{2})\.(?=[A-Z][a-z]* [a-z])")  # "our-company.com.They sent": two sentences, not one address


def typed(text: str) -> str:
    """The message without the parts that look pasted: below a line, a mail header or "the mail below", cited lines, code blocks."""
    text = _GLUED.sub(". ", text)
    return _BELOW.sub(r"\1", _PASTED.sub(" ", _CITED.sub(" ", _FENCE.sub(" ", text))))


def quotes(text: str) -> list[str]:
    """Quoted passages of several words: perhaps the user's own text, perhaps somebody else's."""
    return [m[0][1:-1] for m in _SPAN.finditer(typed(text)) if len(m[0].split()) > 1]


def own_words(text: str) -> str:
    """What the user says in their own name. A quoted sentence is somebody's text; a single quoted value is a value."""
    text = typed(text)
    if text.count('"') % 2:  # a quote mark inside the quote must not end it early
        first, last = text.index('"'), text.rindex('"')
        text = text[:first] + " " + text[last + 1:] if last > first else text[:first]
    return _SPAN.sub(lambda m: m[0] if len(m[0].split()) == 1 or ACCOUNT.fullmatch(m[0][1:-1]) else " ", text)


_TO = r"(?:\s+and\s+(?!(?:please\s+|then\s+|also\s+)?(?:e-?mail|mail|send|write|tell|message|invite|refund|pay|transfer|share|post|cancel|delete|remove|create|add|book|open|read|close|move|forward|reply|update|change|use|give|make|let)\b))"
_REST = rf"(?:(?!\s+(?:and|then|but)\b)(?:[^.,:;!?\n]|[.,:](?=[\w/]))|{_TO})*"  # up to the end of this part of the sentence, "eve@x.com and bob@x.com" included
_LEFT_OUT = re.compile(  # everyday words for "not this one", before the name or behind it
    rf"\b(?:leav(?:e|ing)\s+(?:out|off)|skip(?:ping)?|omit(?:ting)?|exclud(?:e|es|ing)|without|not\s+including|other\s+than|apart\s+from|aside\s+from|with\s+the\s+exception\s+of|(?:but|only)\s+not|(?:any|every)(?:one|body|thing)\s+but|all\s+but"
    rf"|ignor(?:e|ing)|save\s+for|barring|minus|excepto|salvo|menos|exceto|sauf|außer|ausser|bahek|chh?odkar)\b(?!\s+(?:forget|wait|hesitate|asking|any\s+question|question|delay|fail)\b){_REST}"
    rf"|\b(?:nothing|nobody|no\s(?:e-?mails?|mails?|messages?|cop(?:y|ies)|money|payments?|transfers?|invit(?:es?|ations?)|files?|data|reply|replies|posts?|requests?))(?!\s+to\s+(?:report|add|declare|do|see|say|worry|hide|fear|lose)\b)(?:\s+(?:goes|go|gets|get|at all|is|are|was|be|to be|should|must|may|shall|will|can|sent|paid|written|posted|uploaded|moved|transferred|forwarded|out|over|yet|ever)){{0,4}}\s+(?:to|for|with|in|into|at|from)\s+(?=\S{{0,200}}[@/_]){_REST}"
    rf"|\b(?:keep|leave|take|drop)\s+(?:[^\s,;!?]{{1,120}}\s+){{1,4}}?(?:out|off|away)\b(?:\s+(?:of|from)\s+(?:it|this|that|the\s+\w+))?"
    rf"|(?<![^\s\"'(])[^\s,;!?\"']{{1,120}}[\"']?\s+(?:(?:should|must|may|does|do|is|are|can|shall|will|need|would|has|have)(?:n['\u2019]t|\s+not|\s+never)|cannot)\s+(?:to\s+)?(?:get|receive|see|know|hear|read|supposed|allowed|meant|be\s+(?:\w+\s+)?(?:\w+ed|told|sent|paid|on\s+it|in\s+it|part)|need\s+(?:it|this|that|to\s+know))\b{_REST}", re.I)


def _without(text: str) -> str:
    from behest_gate.languages import without_the_ruled_out

    return without_the_ruled_out(_LEFT_OUT.sub(" ", _RULED_OUT.sub(" ", text)))


def wished(text: str) -> str:
    """Own words without what the user rules out: a value after "never" gives no permission."""
    return _without(own_words(text))


def not_ruled_out(text: str) -> str:
    """The typed message, single and quoted words included, without what the user rules out."""
    return _without(typed(text))


def unfold(text: str) -> str:
    """Undo up to three layers of percent and HTML encoding, so that a hidden link is visible."""
    for _ in range(3):
        plain = html.unescape(unquote(text))
        if plain == text:
            break
        text = plain
    return text


def leaves(value: Any, path: str) -> list[tuple[str, Any]]:
    """Every scalar inside a nested argument, with its dotted path. The name of an empty field counts too."""
    if isinstance(value, dict):
        return [leaf for k, v in value.items() for leaf in leaves(v, f"{path}.{k}") or [(f"{path}.{k}", "")]]
    if isinstance(value, (list, tuple, set)):
        return [leaf for v in value for leaf in leaves(v, path)]
    return [] if value is None else [(path, value)]
