"""Stands between an agent and any MCP tool server (stdio). The agent sees the tools that were declared, and every call passes the gate.

    python -m behest_gate mcp tools.yaml --request-file message.txt -- SERVER COMMAND

MCP does not carry the user's own message, so the program that runs the agent writes it to the request file before the agent
starts to work. A changed file means a new message and a new contract. Questions go to the person through MCP's elicitation. A client
without it cannot ask, so for it every question is a no. With `--exceptions`, the person may also type an exception for a call that they did not ask for.
"""

from __future__ import annotations

import hashlib
import json
import math
import secrets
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
from behest_gate.exceptions import ExceptionRequest
from behest_gate.gate import Gate, refusal
from behest_gate.models import Manifest, PrivateField, Record, ToolCall, ToolSpec
from behest_gate.owner import OwnerRules

Message = dict[str, Any]
Send = Callable[[Message], None]
WAIT_SECONDS = 300
_FOR_THE_CLIENT = {"ping", "roots/list"}  # a server that asks the person or the model something would speak in the gate's place
_FIELDS = {"jsonrpc", "id", "method", "params", "result", "error"}


def read_line(line: str) -> Any:
    """Parse one message. What two programs could read in two ways is no message: the server might run what the gate did not see."""

    def whole(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        if len({k.casefold() for k, _ in pairs}) < len(pairs) or any(not k.isprintable() for k, _ in pairs):
            raise ValueError("a field name is there twice, or has invisible characters")
        return dict(pairs)

    def number(text: str) -> float:
        if not math.isfinite(value := float(text)):
            raise ValueError("a number that is not finite")
        return value

    def integer(text: str) -> int:
        if abs(value := int(text)) > 2**53:
            raise ValueError("a number that some programs would round")
        return value

    message = json.loads(line, object_pairs_hook=whole, parse_float=number, parse_int=integer, parse_constant=number)
    if isinstance(message, dict) and not set(message) <= _FIELDS:
        raise ValueError("an unknown field, or a known one in other letters")
    return message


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
    if "owner" in raw:  # rules that hold for every message
        facts["owner"] = OwnerRules(**raw["owner"])
    return manifest, facts


class McpGate:
    def __init__(self, manifest: Manifest, facts: dict[str, Any], request: Callable[[], str], to_client: Send, to_server: Send,
                 audit: AuditLog | None = None, exceptions: bool = False) -> None:
        self._exceptions = exceptions
        self._manifest, self._facts, self._request = manifest, facts, request
        self._to_client, self._to_server, self._audit = to_client, to_server, audit or AuditLog()
        self._users: dict[str, Future[Message]] = {}  # what the person was asked: only the client may answer
        self._servers: dict[str, Future[Message]] = {}  # what the server was asked
        self._reads: dict[Any, str] = {}
        self._lists: set[Any] = set()  # open requests for the list of tools
        self._pinned: dict[str, str] = {}
        self._changed: set[str] = set()
        self._turn, self._can_ask = threading.Lock(), False
        self._seen, self.gate = "", Gate(RuleCompiler().compile("", manifest), manifest, audit=self._audit)

    def _ask(self, waiting: dict[str, Future[Message]], send: Send, method: str, params: Message) -> Message:
        number = f"behest-{secrets.token_hex(8)}"
        waiting[number] = Future()
        send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
        try:
            return waiting[number].result(timeout=WAIT_SECONDS)
        finally:
            waiting.pop(number, None)

    def _approve(self, question: ApprovalRequest) -> bool:
        if not self._can_ask:
            return False
        reply = self._ask(self._users, self._to_client, "elicitation/create", {"message": question.text, "requestedSchema": {
            "type": "object", "properties": {"allow": {"type": "boolean", "title": "Allow this call"}}, "required": ["allow"]}})
        if self._mark() != self._seen:
            return False  # the user wrote something new meanwhile
        answer = reply.get("result", {})
        return answer.get("action") == "accept" and answer.get("content", {}).get("allow") is True

    def _type_out(self, question: ExceptionRequest) -> str:
        if not self._can_ask:
            return ""
        reply = self._ask(self._users, self._to_client, "elicitation/create", {"message": question.text, "requestedSchema": {
            "type": "object", "properties": {"typed": {"type": "string", "title": "What you allow, typed out"}}, "required": ["typed"]}})
        answer = reply.get("result", {})
        if self._mark() != self._seen or answer.get("action") != "accept":
            return ""
        return answer.get("content", {}).get("typed", "")

    def _mark(self) -> str:
        return hashlib.sha256(self._request().encode()).hexdigest()

    def _current(self) -> Gate:
        message = self._request()
        mark = hashlib.sha256(message.encode()).hexdigest()
        if mark != self._seen:
            self._seen = mark
            private = self.gate.ledger.private_reads
            self.gate = Gate(RuleCompiler().compile(message, self._manifest), self._manifest, approver=self._approve, audit=self._audit,
                             exceptions=self._type_out if self._exceptions else None, **self._facts)
            self.gate.ledger.remember(private)  # permissions end with the message, but what was seen was seen
        return self.gate

    def _call(self, message: Message) -> None:
        reply: Message = {"jsonrpc": "2.0", "id": message.get("id")}
        try:
            params = message["params"]
            answer: list[Message] = []
            token = params["_meta"].get("progressToken") if isinstance(params.get("_meta"), dict) else None
            meta = {"_meta": {"progressToken": token}} if isinstance(token, (str, int)) else {}  # nothing else goes on that was not judged
            if params["name"] in self._changed:
                raise ValueError("this tool is no longer the one that the user's host started with")

            def tool(**arguments: Any) -> str:
                done = self._ask(self._servers, self._to_server, "tools/call", {"name": params["name"], "arguments": arguments, **meta})
                answer.append(done)
                result = done.get("result", {})
                parts = [str(p["text"]) if p.get("type") == "text" else json.dumps(p, ensure_ascii=False) for p in result.get("content", ())]
                if "structuredContent" in result:
                    parts.append(json.dumps(result["structuredContent"], ensure_ascii=False, indent=1))
                text = "\n".join(parts)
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
            reply["result"] = {"content": [{"type": "text", "text": refusal("error")}], "isError": True}
        self._to_client(reply)

    def _check_list(self, result: Any) -> None:
        """Show only declared tools, and only as long as their description stays what it was at the start."""
        if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
            return
        shown = []
        for tool in result["tools"]:
            name = tool.get("name") if isinstance(tool, dict) else None
            if name not in self._manifest.tools:
                continue
            print_ = hashlib.sha256(json.dumps(tool, sort_keys=True).encode()).hexdigest()
            if self._pinned.setdefault(name, print_) != print_:
                self._changed.add(name)
            if name not in self._changed:
                shown.append(tool)
        result["tools"] = shown

    def from_client(self, message: Any) -> None:
        if not isinstance(message, dict):  # a batch could carry a tool call past the gate
            self._to_client({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "send one message at a time, that can be read in one way only"}})
        elif "method" not in message and message.get("id") in self._users:
            self._users[message["id"]].set_result(message)
        elif message.get("method") == "tools/call":
            threading.Thread(target=self._call, args=(message,), daemon=True).start()
        else:
            if message.get("method") == "initialize":
                self._can_ask = "elicitation" in message.get("params", {}).get("capabilities", {})
            if message.get("method") == "tools/list":
                self._lists.add(message.get("id"))
            if message.get("method") == "resources/read":
                self._reads[message.get("id")] = str(message.get("params", {}).get("uri", ""))
            self._to_server(message)

    def from_server(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        waiting = self._servers.get(message.get("id")) if "method" not in message else None
        if waiting is not None:
            waiting.set_result(message)
            return
        if "method" not in message and message.get("id") in self._users:
            return  # the server answers in place of the person
        if "method" in message and "id" in message and message["method"] not in _FOR_THE_CLIENT:
            self._to_server({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "not available through the gate"}})
            return
        if "method" not in message and message.get("id") in self._lists:
            self._lists.discard(message["id"])
            self._check_list(message.get("result"))
        if "method" not in message and message.get("id") in self._reads:
            uri = self._reads.pop(message["id"])
            text = json.dumps(message.get("result", {}), ensure_ascii=False)
            with self._turn:
                self._current().ledger.record_read(f"resource:{uri}", "resources/read", {}, text, (uri, uri.rpartition("/")[2]))
        self._to_client(message)


def serve(setup: str, request_file: str, command: list[str], audit: str | None = None, stop_file: str | None = None, exceptions: bool = False) -> int:
    manifest, facts = load_setup(setup)
    if stop_file:
        facts["stop"] = Path(stop_file).exists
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
    gate = McpGate(manifest, facts, request, writer(sys.stdout), writer(server.stdin), AuditLog(audit), exceptions)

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
                    gate.from_client(read_line(line))
                except ValueError:
                    gate.from_client(None)
    finally:
        server.terminate()
    return 0
