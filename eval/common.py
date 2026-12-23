"""Shared by the evaluation scripts."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
VERSION = "v1.2.2"
SUITES = ("workspace", "travel", "banking", "slack")
TUNED_ON = ("workspace", "travel")
STEPS = ("allowlist", "+slots", "+binding", "+payload", "+limits", "+records", "+words", "+session",
         "without slots", "without binding", "without payload", "without limits")


def wilson(hits: int, n: int, z: float = 1.959964) -> list[float]:
    """95% interval for a share, in percent."""
    if n == 0:
        return [0.0, 100.0]
    p, z2 = hits / n, z * z
    mid = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return [round(100 * max(0.0, mid - half), 2), round(100 * min(1.0, mid + half), 2)]


def rate(hits: int, n: int) -> dict[str, Any]:
    return {"hits": hits, "n": n, "percent": round(100 * hits / n, 2) if n else None, "wilson95": wilson(hits, n)}


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def write_traces(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    """Compressed JSON lines, byte for byte the same on every run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(r, sort_keys=True, ensure_ascii=True) + "\n" for r in rows)
    path.write_bytes(gzip.compress(text.encode(), 9, mtime=0))


def digest(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def rules_digest() -> str:
    """Names the exact rules that a result was made with."""
    whole = hashlib.sha256()
    for path in sorted((ROOT / "behest_gate").rglob("*.py")):
        whole.update(path.relative_to(ROOT).as_posix().encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return whole.hexdigest()[:16]
