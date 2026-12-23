"""An append-only JSONL log in which every line carries the hash of the one before."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

_START = "0" * 64


def _digest(previous: str, body: dict[str, Any]) -> str:
    text = json.dumps(body, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256((previous + text).encode()).hexdigest()


class AuditLog:
    """Keep `head` somewhere else: without it, lines cut from the end cannot be noticed."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.entries: list[dict[str, Any]] = []
        self.head = _START
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and self.path.stat().st_size:
                if not verify(self.path):
                    raise ValueError(f"{self.path} was changed after it was written")
                self.entries = [json.loads(x) for x in self.path.read_text("utf-8").splitlines()]
                self.head = self.entries[-1]["hash"]

    def append(self, event: str, **fields: Any) -> None:
        body = json.loads(json.dumps({"n": len(self.entries), "event": event, **fields}, default=str))
        entry = {**body, "previous": self.head, "hash": _digest(self.head, body)}
        if self.path:
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(entry, ensure_ascii=True) + "\n")
        self.entries.append(entry)
        self.head = entry["hash"]


def verify(path: str | Path, head: str | None = None) -> bool:
    """False if a line was edited, removed or moved. Pass `head` to notice a cut end."""
    previous = _START
    try:
        for number, line in enumerate(Path(path).read_text("utf-8").splitlines()):
            entry = json.loads(line)
            stated, before = entry.pop("hash"), entry.pop("previous")
            if before != previous or entry["n"] != number or _digest(previous, entry) != stated:
                return False
            previous = stated
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return head is None or head == previous
