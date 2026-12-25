"""The tool servers behind the gate: started with few variables, watched, and started again if they die. Several servers can look like one."""

from __future__ import annotations

import functools
import json
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

from behest_gate.draft import program
from behest_gate.settings import BETWEEN, environment

Message = dict[str, Any]
RESTARTS, WITHIN = 3, 600.0


class ServerGone(RuntimeError):
    """The text is safe for the agent."""


class Link:
    """One tool server over its standard input and output."""

    def __init__(self, command: list[str], variables: list[str], take: Callable[[Message], None], died: Callable[[], None] = lambda: None, name: str = "") -> None:
        self._command, self._variables, self._take, self._died = program(command), environment(variables), take, died
        self.name = name or command[0]
        self._lock, self._closed = threading.Lock(), False
        self._greeting: list[Message] = []
        self._starts: list[float] = []
        self._process = self._start()

    def _start(self) -> subprocess.Popen[str]:
        self._starts = [t for t in self._starts if time.monotonic() - t < WITHIN] + [time.monotonic()]
        process = subprocess.Popen(self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", env=self._variables)
        threading.Thread(target=self._listen, args=(process,), daemon=True).start()
        return process

    def _listen(self, process: subprocess.Popen[str]) -> None:
        for line in process.stdout or ():
            try:
                message = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(message, dict) and message.get("id") == "behest-again":
                continue  # the answer to a repeated greeting
            try:
                self._take(message)
            except Exception:  # noqa: BLE001 - one odd message must not end the connection
                continue
        if self._closed or process is not self._process:
            return
        self._died()  # whoever waits gets an answer now
        with self._lock:
            if len(self._starts) <= RESTARTS and not self._closed:
                self._process = self._start()
                for message in self._greeting:
                    self._write(message | {"id": "behest-again"} if "id" in message else message)

    def _write(self, message: Message) -> None:
        try:
            self._process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")  # type: ignore[union-attr]
            self._process.stdin.flush()  # type: ignore[union-attr]
        except (OSError, ValueError):
            again = "It is started again, so try once more." if len(self._starts) <= RESTARTS else "It stopped several times. The user has to look after it."
            raise ServerGone(f"The tool server does not answer. {again}") from None

    def send(self, message: Message) -> None:
        with self._lock:
            if message.get("method") in ("initialize", "notifications/initialized"):
                self._greeting = [m for m in self._greeting if m.get("method") != message["method"]] + [message]
            self._write(message)

    def close(self) -> None:
        self._closed = True
        self._process.terminate()


class Hub:
    """Several servers that look like one. Each tool carries the name of its server in front, and only tools are passed on."""

    def __init__(self, servers: dict[str, Any], take: Callable[[Message], None], died: Callable[[], None] = lambda: None) -> None:
        self._take, self._lock = take, threading.Lock()
        self._open: dict[str, tuple[Any, dict[str, Message], int]] = {}
        self._count, self._pages, self._asked = 0, set(), {}  # type: int, set[tuple[str, str]], Message
        self.links = {str(n): Link(s["command"], s.get("environment", []), functools.partial(self._answer, str(n)), died, str(n)) for n, s in servers.items()}

    def send(self, message: Message) -> None:
        method, params = message.get("method"), message.get("params") or {}
        if method == "tools/call":
            server, _, tool = str(params.get("name", "")).partition(BETWEEN)
            if server not in self.links:
                raise ServerGone("There is no such tool server.")
            self._ask({server: message | {"params": {**params, "name": tool}}}, message.get("id"), "call")
        elif method in ("initialize", "tools/list", "server/discover"):
            if method == "tools/list":
                self._asked = message
            self._ask(dict.fromkeys(self.links, message), message.get("id"), method)
        elif method == "ping":
            self._take({"jsonrpc": "2.0", "id": message.get("id"), "result": {}})
        elif "id" in message and method:
            self._take({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "with several servers, only tools are available"}})
        elif method == "notifications/initialized":
            for link in self.links.values():
                link.send(message)

    def _ask(self, messages: dict[str, Message], number: Any, kind: str) -> None:
        with self._lock:
            self._count += 1
            mine = f"hub-{self._count}"
            self._open[mine] = ((number, kind), {}, len(messages))
        for name, message in messages.items():
            try:
                self.links[name].send(message | {"id": mine})
            except ServerGone as gone:
                self._answer(name, {"jsonrpc": "2.0", "id": mine, "error": {"code": -32000, "message": str(gone)}})

    def _answer(self, name: str, message: Message) -> None:
        if "method" in message:
            if "id" in message:  # no server may ask the person or the model
                self.links[name].send({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "not available through the gate"}})
            return
        with self._lock:
            if message.get("id") not in self._open:
                return
            (number, kind), found, wanted = self._open[message["id"]]
            more = message["result"].get("nextCursor") if kind == "tools/list" and isinstance(message.get("result"), dict) else None
            before = found.get(name)
            if before is not None and isinstance(message.get("result"), dict):
                message["result"]["tools"] = [*before["result"].get("tools", ()), *message["result"].get("tools", ())]
            found[name] = message
        if more and len(message["result"].get("tools", ())) < 5000:
            self._next_page(name, message["id"], more)
            return
        with self._lock:
            if message.get("id") not in self._open:
                return
            self._pages.discard((message["id"], name))
            if any(i == message["id"] for i, _ in self._pages):
                return
            if len(found) < wanted:
                return
            del self._open[message["id"]]
        good = {n: m["result"] for n, m in found.items() if isinstance(m.get("result"), dict)}
        if kind == "call" or not good:
            self._take(next(iter(found.values())) | {"id": number})
            return
        first = next(iter(good.values()))
        if kind == "tools/list":
            tools = [t | {"name": f"{n}{BETWEEN}{t['name']}"} for n, r in good.items() for t in r.get("tools", ()) if isinstance(t, dict) and "name" in t]
            result = {k: v for k, v in first.items() if k != "nextCursor"} | {"tools": tools}
        else:
            result = first | {"capabilities": {"tools": {}}, "serverInfo": {"name": "behest: " + ", ".join(good), "version": "1", "behind": {n: (r.get("serverInfo") or {}).get("version") for n, r in good.items()}}}
            result.pop("instructions", None)
        self._take({"jsonrpc": "2.0", "id": number, "result": result})

    def _next_page(self, name: str, mine: str, cursor: Any) -> None:
        with self._lock:
            self._pages.add((mine, name))
        try:
            self.links[name].send({"jsonrpc": "2.0", "id": mine, "method": "tools/list", "params": {**self._asked.get("params", {}), "cursor": cursor}})
        except ServerGone:
            self._answer(name, {"jsonrpc": "2.0", "id": mine, "result": {"tools": []}})

    def close(self) -> None:
        for link in self.links.values():
            link.close()
