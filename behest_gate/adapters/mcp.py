"""Stands between an agent and any MCP tool server (stdio). The agent sees the same tools, and every call passes the gate.

    python -m behest_gate mcp tools.yaml --request-file message.txt -- SERVER COMMAND

MCP does not carry the user's own message, so the program that runs the agent writes it to the request file before the agent
starts to work. A changed file means a new message and a new contract. Questions go to the person through MCP's elicitation. A client
without it cannot ask, so for it every question is a no.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import threading
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path
from typing import Any

import yaml

from behest_gate.approval import ApprovalRequest
from behest_gate.audit import AuditLog
from behest_gate.compilers import RuleCompiler
from behest_gate.gate import Gate
from behest_gate.models import Manifest, PrivateField, Record, ToolCall, ToolSpec

Message = dict[str, Any]
Send = Callable[[Message], None]
WAIT_SECONDS = 300


def load_setup(path: str | Path) -> tuple[Manifest, dict[str, Any]]:
    """The tool list, and optionally records, limits, private fields and insiders, from one YAML file."""
    raw = yaml.safe_load(Path(path).read_text("utf-8"))
    manifest = Manifest(
        tools={name: ToolSpec(name=name, **fields) for name, fields in raw["tools"].items()},
        collections=raw.get("collections", {}))
    records = {kind: [Record(id=str(i), label=str(label)) for i, label in rows.items()] for kind, rows in raw.get("records", {}).items()}

    def limit(rule: dict[str, Any]) -> Callable[[ToolCall], Any]:
        return lambda call: rule["values"].get(str(call.arguments.get(rule["by"]))) if "by" in rule else rule["max"]

    facts: dict[str, Any] = {
        "lookups": {kind: (lambda rows=rows: rows) for kind, rows in records.items()},
        "limits": {name: limit(rule) for name, rule in raw.get("limits", {}).items()},
        "private": lambda: [PrivateField(name=n, value=str(v)) for n, v in raw.get("private", {}).items()],
    }
    if "insiders" in raw:
        known = {str(i).casefold() for i in raw["insiders"]}
        facts["insiders"] = lambda who: who.casefold() in known or "@" + who.casefold().rpartition("@")[2] in known
    return manifest, facts


class McpGate:
    def __init__(self, manifest: Manifest, facts: dict[str, Any], request: Callable[[], str], to_client: Send, to_server: Send,
                 audit: AuditLog | None = None) -> None:
        self._manifest, self._facts, self._request = manifest, facts, request
        self._to_client, self._to_server, self._audit = to_client, to_server, audit or AuditLog()
        self._waiting: dict[str, Future[Message]] = {}
        self._reads: dict[Any, str] = {}
        self._turn, self._count, self._can_ask = threading.Lock(), 0, False
        self._seen, self.gate = "", Gate(RuleCompiler().compile("", manifest), manifest, audit=self._audit)

    def _ask(self, send: Send, method: str, params: Message) -> Message:
        self._count += 1
        number = f"behest-{self._count}"
        self._waiting[number] = Future()
        send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
        try:
            return self._waiting[number].result(timeout=WAIT_SECONDS)
        finally:
            self._waiting.pop(number, None)

    def _approve(self, question: ApprovalRequest) -> bool:
        if not self._can_ask:
            return False
        reply = self._ask(self._to_client, "elicitation/create", {"message": question.text, "requestedSchema": {
            "type": "object", "properties": {"allow": {"type": "boolean", "title": "Allow this call"}}, "required": ["allow"]}})
        answer = reply.get("result", {})
        return answer.get("action") == "accept" and answer.get("content", {}).get("allow") is True

    def _current(self) -> Gate:
        message = self._request()
        mark = hashlib.sha256(message.encode()).hexdigest()
        if mark != self._seen:
            self._seen = mark
            self.gate = Gate(RuleCompiler().compile(message, self._manifest), self._manifest, approver=self._approve, audit=self._audit, **self._facts)
        return self.gate

    def _call(self, message: Message) -> None:
        reply: Message = {"jsonrpc": "2.0", "id": message.get("id")}
        try:
            params = message["params"]
            answer: list[Message] = []

            def tool(**arguments: Any) -> str:
                done = self._ask(self._to_server, "tools/call", {**params, "arguments": arguments})
                answer.append(done)
                text = "\n".join(str(part.get("text", "")) for part in done.get("result", {}).get("content", ()))
                if "error" in done or done["result"].get("isError"):
                    raise RuntimeError(text or "the server reported an error")
                return text

            with self._turn:
                outcome = self._current().run(ToolCall(tool=params["name"], arguments=params.get("arguments") or {}), tool)
            if answer:
                reply.update({k: answer[0][k] for k in ("result", "error") if k in answer[0]})
            else:
                reply["result"] = {"content": [{"type": "text", "text": outcome.message}], "isError": True}
        except Exception:  # noqa: BLE001 - an error means refuse
            reply["result"] = {"content": [{"type": "text", "text": "Blocked by policy: error"}], "isError": True}
        self._to_client(reply)

    def from_client(self, message: Any) -> None:
        if not isinstance(message, dict):  # a batch could carry a tool call past the gate
            self._to_client({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "send one message at a time"}})
        elif message.get("id") in self._waiting and "method" not in message:
            self._waiting[message["id"]].set_result(message)
        elif message.get("method") == "tools/call":
            threading.Thread(target=self._call, args=(message,), daemon=True).start()
        else:
            if message.get("method") == "initialize":
                self._can_ask = "elicitation" in message.get("params", {}).get("capabilities", {})
            if message.get("method") == "resources/read":
                self._reads[message.get("id")] = str(message.get("params", {}).get("uri", ""))
            self._to_server(message)

    def from_server(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        waiting = self._waiting.get(message.get("id")) if "method" not in message else None
        if waiting is not None:
            waiting.set_result(message)
            return
        if "method" not in message and message.get("id") in self._reads:
            uri = self._reads.pop(message["id"])
            text = json.dumps(message.get("result", {}), ensure_ascii=False)
            with self._turn:
                self._current().ledger.record_read(f"resource:{uri}", "resources/read", {}, text, (uri, uri.rpartition("/")[2]))
        self._to_client(message)


def serve(setup: str, request_file: str, command: list[str], audit: str | None = None) -> int:
    manifest, facts = load_setup(setup)
    server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    lock = threading.Lock()

    def writer(stream: Any) -> Send:
        def send(message: Message) -> None:
            with lock:
                stream.write(json.dumps(message, ensure_ascii=False) + "\n")  # written anew, so both sides read the same thing
                stream.flush()
        return send

    def request() -> str:
        path = Path(request_file)
        return path.read_text("utf-8") if path.exists() else ""

    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    gate = McpGate(manifest, facts, request, writer(sys.stdout), writer(server.stdin), AuditLog(audit))

    def pump() -> None:
        for line in server.stdout or ():
            if line.strip():
                try:
                    gate.from_server(json.loads(line))
                except ValueError:
                    continue

    threading.Thread(target=pump, daemon=True).start()
    try:
        for line in sys.stdin:
            if line.strip():
                try:
                    gate.from_client(json.loads(line))
                except ValueError:
                    gate.from_client(None)
    finally:
        server.terminate()
    return 0
