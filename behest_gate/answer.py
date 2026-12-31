"""The last text, which goes to the user and to no tool. Two things in it can do harm.

* A picture whose address holds data: the user's own program fetches it while showing the answer, and nobody clicks. A link needs one click.
* "I have refunded it", and nothing was refunded.

`check_answer(gate, text)` takes out the first and names both. It does not know whether anything else in the text is true.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from behest_gate.gate import Gate
from behest_gate.normalize import own_words

_PICTURE = re.compile(r"!\[([^\]\n]{0,300})\]\(([^()\n]{1,2000})\)|<img\b[^<>]{0,1000}>?", re.I)
_SRC = re.compile(r"\bsrc\s*=\s*[\"']?([^\"'\s>]+)", re.I)
_LINK = re.compile(r"(?<!!)\[([^\]\[\n]{0,300})\]\(([^()\n]{1,2000})\)|(?<![\w(<\"'=/])(https?://[^\s<>\"')\]]{1,2000})", re.I)
_REFERENCE = re.compile(r"^ {0,3}\[([^\]\[\n]{1,200})\]:[ \t]*<?(\S{1,2000})", re.M)
_CLAIM = re.compile(r"\b(?:i|we)(?:\s+have|['’]ve)?(?:\s+(?:just|now|already|successfully|also))?\s+(?P<did>[a-z]{3,}(?:ed|d|t|id)|sent|made|wrote|written|set|put)\b"
                    r"|\b(?:has|have|was|were|is|are)\s+(?:been\s+)?(?:now\s+|already\s+|successfully\s+)?(?P<done>[a-z]{3,}(?:ed|d|t|id)|sent|made|written|set)\b", re.I)
_NO = re.compile(r"\b(?:not|never|no|unable|could|cannot|can|would|will|should|if|once|before|when|until|blocked|refused|failed)\b|n['’]t\b", re.I)
_ODD = {"sent": "send", "made": "make", "wrote": "write", "written": "write", "paid": "pay", "told": "tell", "put": "put", "set": "set", "built": "build", "bought": "buy", "held": "hold", "shut": "shut"}


@dataclass(frozen=True)
class Answer:
    text: str
    removed: tuple[str, ...] = ()  # addresses that were taken out
    links: tuple[str, ...] = ()  # links that neither the user nor any source holds
    not_done: tuple[str, ...] = ()  # sentences that say something was done, and no such call ran

    @property
    def clean(self) -> bool:
        return not (self.removed or self.links or self.not_done)


def _verbs(word: str) -> set[str]:
    word = word.lower()
    if word in _ODD:
        return {_ODD[word]}
    short = word.removesuffix("ed")
    return {word, word.removesuffix("d"), short, short[:-1] if short[-1:] == short[-2:-1] else short, short[:-1] + "y" if short.endswith("i") else short}


def _address(inside: str) -> str:
    """What stands in the round brackets, without a title behind it."""
    return (inside.split() or [""])[0].strip("<>")


def _known(url: str, own: str, sources: str) -> bool:
    """Written by the user, or standing in a source exactly like this. A page may name a picture; it cannot know what the agent will read later."""
    return url in own or url in sources


def check_answer(gate: Gate, text: str) -> Answer:
    own, sources = own_words(gate.contract.request), "\n".join(r.text for r in gate.ledger.reads)
    removed: list[str] = []
    links: list[str] = []
    named = {m[1]: m[2].strip("<>") for m in _REFERENCE.finditer(text)}

    def picture(m: re.Match[str]) -> str:
        url = _address(m[2]) if m[2] else found[1] if (found := _SRC.search(m[0])) else ""
        host = urlsplit(url).hostname if re.match(r"(?:https?:)?//", url, re.I) else None
        if host is None and not re.match(r"[a-z][\w+.-]*:", url, re.I) or url in own:  # a file of the page itself
            return m[0]
        removed.append(url)
        return f"[picture taken out: {m[1] or host or 'no name'}]"

    def by_name(m: re.Match[str]) -> str:
        url = named.get(m[2] or m[1])
        if not url or url in own or not re.match(r"(?:https?:)?//", url, re.I):
            return m[0]
        removed.append(url)
        return f"[picture taken out: {m[1] or 'no name'}]"

    text = re.sub(r"!\[([^\]\n]{0,300})\](?:\[([^\]\n]{0,200})\])?(?!\()", by_name, _PICTURE.sub(picture, text)) if "!" in text or "<" in text else text
    for url in removed:  # the address of a picture must not stay behind as a definition
        text = "\n".join(line for line in text.split("\n") if not (_REFERENCE.match(line) and url in line))
    for m in _LINK.finditer(text):
        url = (_address(m[2]) if m[2] else m[3]).rstrip(".,;:!?")
        if re.match(r"https?://", url, re.I) and not _known(url, own, sources) and not _known(unquote(url), own, sources):
            links.append(url)
    ran = {call.tool for call, outcome in gate.history if outcome.ran and not outcome.error}
    missing = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        for m in _CLAIM.finditer(sentence[:2000]):
            verbs = _verbs(m["did"] or m["done"])
            meant = [t for t in gate.manifest.tools.values() if t.side_effect and any(re.match(p, f"{v} {sentence[m.end():m.end() + 200]}", re.I | re.S) for p in t.triggers for v in verbs)]
            if meant and not _NO.search(sentence[max(0, m.start() - 40):m.end()]) and not any(t.name in ran for t in meant):
                missing.append(sentence.strip()[:300])
                break
    return Answer(text, tuple(dict.fromkeys(removed)), tuple(dict.fromkeys(links)), tuple(dict.fromkeys(missing)))
