"""Remembers what the agent read, so that a value can be traced to its line."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from behest_gate.models import SourceRef
from behest_gate.normalize import SHORT_CODE, Lines, canonical, contains_token, extract, leaves, occurs

MOST_CHARACTERS, MOST_READS, MOST_CODES = 5_000_000, 10_000, 5_000  # more would make each decision slow


@dataclass(frozen=True)
class Read:
    source_id: str
    tool: str
    text: str
    names: tuple[str, ...] = ()
    collection: str | None = None
    trusted: bool = False  # nobody outside can write here
    private: bool = False
    asked: str = ""  # what the agent put into the call; a page that repeats it proves nothing
    site: str = ""  # the host, if this is a page that was opened
    after: int = 0  # how many texts had left when this was read
    parts: tuple[tuple[str, str], ...] = ()  # the result once more, part by part: ("order.agreed_amount", "20")


class Structured(str):
    """The text of a result, and the same result as data, for a host that has both."""

    data: Any = None

    @classmethod
    def of(cls, text: str, data: Any) -> Structured:
        made = cls(text)
        made.data = data
        return made


def parts_of(result: Any) -> list[tuple[str, str]]:
    """Every value with the name of its field. A text is taken apart only if all of it is JSON that can be read in one way."""
    data = result.data if isinstance(result, Structured) and result.data is not None else result
    if isinstance(data, str):
        def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            if len({k.casefold() for k, _ in pairs}) < len(pairs):
                raise ValueError("a field is there twice")
            return dict(pairs)

        try:
            data = json.loads(data, object_pairs_hook=once)
        except (ValueError, RecursionError):
            return []
    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")
    return [(path.lstrip("."), str(leaf)) for path, leaf in leaves(data, "")] if isinstance(data, (dict, list, tuple)) else []


def codes_in(text: str) -> set[str]:
    """Codes, keys and long numbers, written the plain way."""
    found = {*extract("secret", text), *SHORT_CODE.findall(text)}
    return {plain for code in found if 4 <= len(plain := re.sub(r"[^a-z0-9]", "", canonical(code))) <= 200}


def pieces(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{2,}", re.sub(r"(?<=\w)[-_](?=\w)", "", canonical(text))))


def tiled(code: str, given: set[str]) -> bool:
    """Can the code be laid out with these pieces, end to end?"""
    least = 2 if len(code) <= 8 else 3
    parts = [p for p in given if least <= len(p) < len(code) and p in code]
    reach = {0}
    for place in range(len(code)):
        if place in reach:
            reach |= {place + len(p) for p in parts if code.startswith(p, place)}
    return len(code) in reach


class SessionLedger:
    def __init__(self) -> None:
        self.codes: set[str] = set()  # what the agent has read, and must not hand out in pieces
        self.sent: list[tuple[str, str]] = []  # to whom, and which text: every text that left with a call
        self._reads: list[Read] = []
        self._size = 0
        self._lines: dict[str, Lines] = {}  # each text once, taken apart

    def __len__(self) -> int:
        return len(self._reads)

    def record_read(
        self,
        source_id: str,
        tool: str,
        args: dict[str, Any] | None,
        text: str,
        names: Iterable[str] = (),
        collection: str | None = None,
        trusted: bool = False,
        private: bool = False,
        site: str = "",
        parts: Iterable[tuple[str, str]] = (),
    ) -> None:
        asked = "\n".join(str(leaf) for value in (args or {}).values() for _, leaf in leaves(value, ""))
        text = str(text)
        if len(self.codes) < MOST_CODES:
            self.codes |= codes_in(text)
        self._size += len(text)
        self._reads.append(Read(source_id, tool, text, (source_id, *names), collection, trusted, private, asked, site, len(self.sent), tuple(parts)))
        self._make_room()

    def _make_room(self) -> None:
        """Forget the oldest texts, never that they were read. A value that stood in them is then refused or asked about, not allowed."""
        place = 0
        while self._size > MOST_CHARACTERS and place < len(self._reads) - 1:
            self._size -= len(self._reads[place].text)
            self._lines.pop(self._reads[place].text, None)
            self._reads[place] = replace(self._reads[place], text="", asked="", parts=())
            place += 1
        if len(self._reads) > MOST_READS:  # many small ones: keep what is private, and the newest
            half = len(self._reads) - MOST_READS // 2
            self._lines.clear()
            self._reads = [r for r in self._reads[:half] if r.private][-MOST_READS // 2:] + self._reads[half:]

    def record_sent(self, who: str, text: str) -> None:
        self.sent.append((who, text[:MOST_CHARACTERS // 10]))
        while sum(len(t) for _, t in self.sent) > MOST_CHARACTERS:
            del self.sent[0]

    def wrote(self, value: Any, kind: str, read: Read) -> bool:
        """Did the agent itself put this value into a text before it read it here? Then it may read its own words."""
        return any(occurs(value, text, kind) for _, text in self.sent[:read.after])

    def remember(self, reads: Iterable[Read], before: SessionLedger | None = None) -> None:
        """Private reads of earlier messages, and what was sent. Their text is no source for a new value."""
        if before is not None:
            self.codes |= before.codes
            self.sent = [*before.sent, *self.sent]
        self._reads += [replace(r, text="", names=(), asked="", parts=()) for r in reads]

    @property
    def reads(self) -> tuple[Read, ...]:
        return tuple(self._reads)

    @property
    def private_reads(self) -> list[Read]:
        return [r for r in self._reads if r.private]

    def pages(self, site: str) -> list[Read]:
        """What was read on this site. Each of these calls passed the gate."""
        return [r for r in self._reads if site and r.site == site]

    def named(self, sources: Iterable[str]) -> list[Read]:
        """The reads that a user's words point to."""
        wanted = list(sources)
        return [
            r for r in self._reads
            if any(s == r.collection or any(contains_token(s, n) for n in r.names) for s in wanted)
        ]

    def _apart(self, text: str) -> Lines:
        lines = self._lines.get(text)
        if lines is None:
            lines = self._lines[text] = Lines(text)
        return lines

    def values(self, kind: str, reads: list[Read]) -> list[str]:
        """All values of one kind in these reads."""
        return self._apart(reads[0].text).all(kind) if len(reads) == 1 else extract(kind, "\n".join(r.text for r in reads))

    def find(self, value: Any, kind: str = "text", reads: Iterable[Read] | None = None) -> list[SourceRef]:
        found = []
        for read in self._reads if reads is None else reads:
            lines = self._apart(read.text)
            for number in lines.holding(value, kind):
                found.append(SourceRef(source_id=read.source_id, tool=read.tool, line_number=number + 1, line=lines.lines[number].strip()[:300]))
        return found
