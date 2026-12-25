"""Send each line of the log to other systems too. A receiver that is down never stops the gate, and what it missed stands in the log."""

from __future__ import annotations

import json
import logging
import os
import queue
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

_LOG = logging.getLogger("behest")
Entry = dict[str, Any]
_NUMBER = {"allow": (9, "INFO"), "confirm": (10, "INFO2"), "deny": (13, "WARN")}


def as_event(entry: Entry) -> Entry:
    """One flat JSON object in everyday names, as log collectors like it."""
    codes = [r["code"] for r in entry.get("reasons", ())]
    return {"timestamp": entry["time"], "service": "behest", "event": entry["event"], "tool": entry.get("tool"), "verdict": entry.get("verdict"), "ran": entry.get("ran"),
            "codes": codes, "person": entry.get("person"), "role": entry.get("role"), "session": entry.get("session"), "rules": entry.get("rules"), "line": entry["n"], "hash": entry["hash"]}


def as_otlp(entries: list[Entry]) -> Entry:
    """OpenTelemetry logs in the JSON form of OTLP/HTTP. Arguments are left out: they can hold personal data."""
    def value(v: Any) -> Entry:
        return {"boolValue": v} if isinstance(v, bool) else {"intValue": str(v)} if isinstance(v, int) else {"arrayValue": {"values": [value(x) for x in v]}} if isinstance(v, list) else {"stringValue": str(v)}

    records = []
    for entry in entries:
        event = as_event(entry)
        number, text = _NUMBER.get(str(entry.get("verdict")), (9, "INFO"))
        nanoseconds = str(int(datetime.fromisoformat(entry["time"]).timestamp() * 1e9))
        records.append({"timeUnixNano": nanoseconds, "observedTimeUnixNano": nanoseconds, "severityNumber": number, "severityText": text, "body": {"stringValue": f"{entry['event']} {entry.get('tool') or ''}".strip()},
                        "attributes": [{"key": f"behest.{k}", "value": value(v)} for k, v in event.items() if v is not None and k not in ("timestamp", "service")]})
    return {"resourceLogs": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "behest"}}]}, "scopeLogs": [{"scope": {"name": "behest_gate"}, "logRecords": records}]}]}


def to_lines(path: str | Path) -> Callable[[Entry], None]:
    """Append to a file that a log collector watches."""
    def sink(entry: Entry) -> None:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as handle:
            handle.write(json.dumps(as_event(entry), ensure_ascii=False) + "\n")
    return sink


class ToOtlp:
    """POST to an OpenTelemetry collector, such as http://127.0.0.1:4318/v1/logs, from a thread of its own.

    A key for the address comes from the variable OTEL_EXPORTER_OTLP_HEADERS ("name=value,name=value"), as in other OpenTelemetry programs.
    """

    def __init__(self, url: str, seconds: float = 1.0) -> None:
        if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
            raise ValueError("the address of the collector must begin with https://, or be on this computer")
        self._url, self._pause, self._waiting = url, seconds, queue.Queue[Entry](maxsize=10_000)
        self.lost = 0
        self._headers = dict(p.split("=", 1) for p in os.environ.get("OTEL_EXPORTER_OTLP_HEADERS", "").split(",") if "=" in p)
        threading.Thread(target=self._work, daemon=True).start()

    def __call__(self, entry: Entry) -> None:
        try:
            self._waiting.put_nowait(entry)
        except queue.Full:
            self.lost += 1

    def _work(self) -> None:
        while True:
            some = [self._waiting.get()]
            time.sleep(self._pause)
            while len(some) < 500 and not self._waiting.empty():
                some.append(self._waiting.get_nowait())
            self.send(some)
            for _ in some:
                self._waiting.task_done()

    def send(self, entries: list[Entry]) -> None:
        for turn in range(3):
            try:
                request = urllib.request.Request(self._url, json.dumps(as_otlp(entries)).encode(), {"Content-Type": "application/json", **self._headers})
                with urllib.request.urlopen(request, timeout=10):
                    return
            except OSError as problem:
                if turn == 2:
                    self.lost += len(entries)
                    _LOG.warning("%d lines did not reach the collector: %s", len(entries), problem)
                else:
                    time.sleep(turn + 1)

    def finish(self, seconds: float = 10) -> None:
        until = time.monotonic() + seconds
        while self._waiting.unfinished_tasks and time.monotonic() < until:
            time.sleep(0.05)


def main(path: str, kind: str, target: str) -> int:
    """Send a whole log once."""
    from behest_gate.audit import read

    entries = [e for e in read(path) if "time" in e]
    if kind == "otlp":
        sender = ToOtlp(target)
        for start in range(0, len(entries), 500):
            sender.send(entries[start:start + 500])
        print(f"{len(entries) - sender.lost} lines sent, {sender.lost} lost", file=sys.stderr)
        return 1 if sender.lost else 0
    out = sys.stdout if target == "-" else open(target, "w", encoding="utf-8")  # noqa: SIM115
    for entry in entries:
        out.write(json.dumps(as_event(entry), ensure_ascii=False) + "\n")
    out.flush()
    return 0
