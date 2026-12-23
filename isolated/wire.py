"""One JSON message on each line, over TCP. Used by all four parts."""

from __future__ import annotations

import json
import os
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

LONGEST = 1_000_000


def secret(name: str) -> str:
    """From the file that Docker mounts. A part without the file does not know the secret."""
    path = Path(os.environ.get("SECRETS", "/run/secrets")) / name
    value = path.read_text("utf-8").strip()
    if len(value) < 16:
        raise SystemExit(f"{name} is missing or too short")
    return value


def dial(host: str, port: int, wait: float = 30) -> socket.socket:
    end = time.monotonic() + wait
    while True:
        try:
            link = socket.create_connection((host, port), timeout=5)
            link.settimeout(None)
            return link
        except OSError:
            if time.monotonic() > end:
                raise
            time.sleep(0.3)


class Wire:
    def __init__(self, link: socket.socket) -> None:
        self._link, self._file, self._lock = link, link.makefile("rb"), threading.Lock()

    def send(self, message: Any) -> None:
        with self._lock:
            self._link.sendall((json.dumps(message, ensure_ascii=False) + "\n").encode())

    def lines(self) -> Iterator[str]:
        """Ends when the other side hangs up or sends a line that is too long."""
        while True:
            try:
                line = self._file.readline(LONGEST + 1)
            except OSError:
                return
            if not line or len(line) > LONGEST:
                return
            yield line.decode("utf-8", "replace")

    def close(self) -> None:
        self._link.close()
