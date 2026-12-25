"""An append-only JSONL log in which every line carries the hash of the one before. Several gates may write to one log."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import sys
import threading
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

_START = "0" * 64
_KEPT = 5000  # entries that stay in memory
Sink = Callable[[dict[str, Any]], Any]


def _digest(previous: str, body: dict[str, Any]) -> str:
    text = json.dumps(body, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256((previous + text).encode()).hexdigest()


@contextlib.contextmanager
def _alone(path: Path) -> Iterator[None]:
    """Only one program at a time. The system frees the lock if that program dies."""
    handle = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle, msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                os.lseek(handle, 0, os.SEEK_SET)
                msvcrt.locking(handle, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
            yield
    finally:
        os.close(handle)


def _last_line(path: Path) -> dict[str, Any] | None:
    if not path.exists() or not (size := path.stat().st_size):
        return None
    with path.open("rb") as handle:
        block = 0
        while True:
            block = min(size, block + 65536)
            handle.seek(size - block)
            lines = handle.read(block).rstrip(b"\n").split(b"\n")
            if len(lines) > 1 or block == size:
                found: dict[str, Any] = json.loads(lines[-1])
                return found


def _signer(key: str | Path | None) -> Callable[[str], str] | None:
    if key is None:
        return None
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private = Ed25519PrivateKey.from_private_bytes(Path(key).read_bytes())
    return lambda text: base64.b64encode(private.sign(text.encode())).decode()


class AuditLog:
    """A file, or a folder with one file for each day. Send `head` somewhere else (`sinks`): without it, lines cut from the end cannot be noticed.

    key: a file made with `python -m behest_gate.adapters.signed keygen`. Each line is then signed, so nobody without the key can write a new history.
    hide: masks texts before they are written. sinks: receive each entry too; one that fails never stops the gate.
    """

    def __init__(self, path: str | Path | None = None, *, key: str | Path | None = None, hide: Callable[[Any], Any] | None = None,
                 context: Callable[[], dict[str, Any]] | None = None, sinks: Iterable[Sink] = (), keep_days: int | None = None) -> None:
        self.path = Path(path) if path else None
        self.entries: list[dict[str, Any]] = []
        self.head = _START
        self._count, self._context, self._hide, self._sign = 0, context, hide, _signer(key)
        self._sinks, self._keep_days, self._lock = list(sinks), keep_days, threading.Lock()
        self._mine: tuple[Path, int, str] | None = None  # where the last line of this log ended
        self._daily = self.path is not None and (self.path.is_dir() or str(path).endswith(("/", "\\")))
        if self.path:
            (self.path if self._daily else self.path.parent).mkdir(parents=True, exist_ok=True)
            with _alone(self._lock_file()):
                if not verify(self.path):
                    raise ValueError(f"{self.path} was changed after it was written")
                self._continue()

    def _lock_file(self) -> Path:
        assert self.path is not None
        return self.path / ".lock" if self._daily else self.path.with_name(self.path.name + ".lock")

    def _today(self) -> Path:
        assert self.path is not None
        return self.path / f"{datetime.now(UTC):%Y-%m-%d}.jsonl" if self._daily else self.path

    def _continue(self) -> None:
        """Another gate may have written since: go on after its last line."""
        assert self.path is not None
        for file in reversed(_files(self.path)):
            if (last := _last_line(file)) is not None:
                self.head, self._count = last["hash"], last["n"] + 1
                return
        self.head, self._count = _START, 0

    def _untouched(self) -> None:
        """What this log wrote last must still stand there."""
        if self._mine is None:
            return
        file, end, line = self._mine
        with file.open("rb") as handle:
            handle.seek(end - len(line))
            if handle.read(len(line)).decode("ascii", "replace") != line:
                raise ValueError(f"{file} was changed after it was written")

    def append(self, event: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            if self.path is None:
                return self._write(None, event, fields)
            with _alone(self._lock_file()):
                self._untouched()
                self._continue()
                return self._write(self._today(), event, fields)

    def _write(self, file: Path | None, event: str, fields: dict[str, Any]) -> dict[str, Any]:
        about = self._context() if self._context else {}
        body = {"n": self._count, "time": datetime.now(UTC).isoformat(timespec="milliseconds"), "event": event, **about, **fields}
        body = json.loads(json.dumps(body, default=str))
        if self._hide:
            body = {k: v if k in ("n", "time", "event", "digest", "rules", "session") else self._hide(v) for k, v in body.items()}
        entry = {**body, "previous": self.head, "hash": _digest(self.head, body)}
        if self._sign:
            entry["signature"] = self._sign(entry["hash"])
        if file is not None:
            line = json.dumps(entry, ensure_ascii=True) + "\n"
            new = not file.exists()
            with os.fdopen(os.open(file, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600), "ab") as handle:
                handle.write(line.encode("ascii"))
                handle.flush()
                os.fsync(handle.fileno())
                self._mine = (file, handle.tell(), line)
            if new and self._daily and self._keep_days:
                self._forget_old()
        self.entries.append(entry)
        del self.entries[:-_KEPT]
        self.head, self._count = entry["hash"], self._count + 1
        for sink in self._sinks:
            with contextlib.suppress(Exception):
                sink(entry)
        return entry

    def _forget_old(self) -> None:
        assert self.path is not None
        oldest = f"{datetime.now(UTC) - timedelta(days=self._keep_days or 0):%Y-%m-%d}"
        for file in _files(self.path):
            if file.stem < oldest:
                file.unlink()


def _files(path: Path) -> list[Path]:
    return sorted(path.glob("????-??-??.jsonl")) if path.is_dir() else [path]


def read(path: str | Path) -> Iterator[dict[str, Any]]:
    """Every entry, oldest first."""
    for file in _files(Path(path)):
        if file.exists():
            with file.open(encoding="utf-8") as handle:
                yield from (json.loads(line) for line in handle if line.strip())


def verify(path: str | Path, head: str | None = None, public: str | None = None) -> bool:
    """False if a line was edited, removed or moved. Pass `head` to notice a cut end, and the public key to notice a history written anew.

    In a folder, old days may be gone. The first line that is left then says how many came before it.
    """
    previous, number = _START, 0
    try:
        check = None
        if public is not None:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

            check = Ed25519PublicKey.from_public_bytes(base64.b64decode(public))
        folder = Path(path).is_dir()
        for place, entry in enumerate(read(path)):
            stated, before, signature = entry.pop("hash"), entry.pop("previous"), entry.pop("signature", None)
            if place == 0 and folder:
                previous, number = before, entry["n"]
            if before != previous or entry["n"] != number or _digest(previous, entry) != stated:
                return False
            if check is not None:
                check.verify(base64.b64decode(signature), stated.encode())
            previous, number = stated, number + 1
    except Exception:  # noqa: BLE001 - what cannot be read or checked is not intact
        return False
    return head is None or head == previous
