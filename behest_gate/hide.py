"""Hide secrets before a text goes to the agent or into the log. Patterns only: what no pattern describes stays visible."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any

from behest_gate.normalize import EMAIL

_CARD = re.compile(r"(?<![\w-])\d(?:[ -]?\d){12,18}(?![\w-])")
_IBAN = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?(?!\w)")
KNOWN: dict[str, re.Pattern[str]] = {
    "keys": re.compile(
        r"-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----.*?(?:-----END [A-Z ]{0,30}PRIVATE KEY-----|\Z)"
        r"|(?<!\w)(?:sk|pk|rk)[-_](?:live|test|proj|ant)?[-_A-Za-z0-9]{16,}|(?<!\w)gh[pousr]_[A-Za-z0-9]{20,}|(?<!\w)github_pat_\w{20,}|(?<!\w)xox[abeprs]-[\w-]{10,}"
        r"|(?<!\w)A[KS]IA[A-Z0-9]{16}(?!\w)|(?<!\w)eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}", re.S),
    "passwords": re.compile(r"(?i)((?:pass(?:word|wd|code|phrase)?|secret|api[ _-]?key|access[ _-]?token)[\"']?\s{0,3}(?:is|[:=])\s{0,3}[\"']?)([^\s\"',;]{4,200})"),
    "cards": _CARD,
    "accounts": _IBAN,
    "emails": EMAIL,
}


def _luhn(digits: str) -> bool:
    total = 0
    for place, digit in enumerate(reversed(digits)):
        number = int(digit) * (1 + place % 2)
        total += number - 9 if number > 9 else number
    return total % 10 == 0


class Hider:
    """Hider(["keys", "cards"], {"customer number": r"C-\\d{6}"}, private=lambda: [...])"""

    def __init__(self, known: Iterable[str] = (), own: dict[str, str] | None = None, private: Callable[[], Iterable[Any]] | None = None) -> None:
        unknown = set(known) - KNOWN.keys()
        if unknown:
            raise ValueError(f"unknown kinds to hide: {', '.join(sorted(unknown))}. Known are: {', '.join(KNOWN)}")
        self._patterns = {n: KNOWN[n] for n in known} | {n: re.compile(p) for n, p in (own or {}).items()}
        self._private = private

    def text(self, text: str) -> str:
        for name, pattern in self._patterns.items():
            if name == "passwords":
                text = pattern.sub(lambda m: f"{m[1]}[hidden: password]", text)
            elif name == "cards":
                text = pattern.sub(lambda m: "[hidden: card]" if _luhn(re.sub(r"\D", "", m[0])) else m[0], text)
            else:
                text = pattern.sub(f"[hidden: {name.removesuffix('s')}]", text)
        for field in self._private() if self._private else ():
            if len(field.value) >= 4:
                text = re.sub(re.escape(field.value), f"[hidden: {field.name}]", text, flags=re.I)
        return text

    def tree(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {self.text(str(k)): self.tree(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.tree(v) for v in value]
        if isinstance(value, int) and not isinstance(value, bool) and self.text(str(value)) != str(value):
            return self.text(str(value))
        return value
