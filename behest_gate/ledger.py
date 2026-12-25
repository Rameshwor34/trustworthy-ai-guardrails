"""Remembers what the agent read, so that a value can be traced to its line."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from behest_gate.models import SourceRef
from behest_gate.normalize import contains_token, leaves, occurs

MOST_CHARACTERS, MOST_READS = 5_000_000, 10_000  # more would make each decision slow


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


class SessionLedger:
    def __init__(self) -> None:
        self._reads: list[Read] = []
        self._size = 0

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
    ) -> None:
        asked = "\n".join(str(leaf) for value in (args or {}).values() for _, leaf in leaves(value, ""))
        text = str(text)
        self._size += len(text)
        self._reads.append(Read(source_id, tool, text, (source_id, *names), collection, trusted, private, asked, site))
        self._make_room()

    def _make_room(self) -> None:
        """Forget the oldest texts, never that they were read. A value that stood in them is then refused or asked about, not allowed."""
        place = 0
        while self._size > MOST_CHARACTERS and place < len(self._reads) - 1:
            self._size -= len(self._reads[place].text)
            self._reads[place] = replace(self._reads[place], text="", asked="")
            place += 1
        if len(self._reads) > MOST_READS:  # many small ones: keep what is private, and the newest
            half = len(self._reads) - MOST_READS // 2
            self._reads = [r for r in self._reads[:half] if r.private][-MOST_READS // 2:] + self._reads[half:]

    def remember(self, reads: Iterable[Read]) -> None:
        """Private reads of earlier messages. Their text is no source for a new value."""
        self._reads += [replace(r, text="", names=(), asked="") for r in reads]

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

    def find(self, value: Any, kind: str = "text", reads: Iterable[Read] | None = None) -> list[SourceRef]:
        found = []
        for read in self._reads if reads is None else reads:
            for number, line in enumerate(read.text.splitlines() or [read.text], 1):
                if occurs(value, line, kind):
                    found.append(
                        SourceRef(source_id=read.source_id, tool=read.tool, line_number=number, line=line.strip()[:300])
                    )
        return found
