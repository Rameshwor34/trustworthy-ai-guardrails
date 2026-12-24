"""Stands between an agent and any MCP tool server (stdio). The agent sees the tools that were declared, and every call passes the gate.

    python -m behest_gate mcp tools.yaml --desk -- SERVER COMMAND
    python -m behest_gate mcp tools.yaml --request-file message.txt -- SERVER COMMAND

MCP does not carry the user's own message. With `--desk` the person writes it in a page on this computer, which also shows the questions and has
a stop button, so this works with every client. Otherwise the program that runs the agent writes the message to the request file before the agent
starts to work. A changed message means a new contract. Without the desk, questions go to the person through MCP's elicitation. A client
without it cannot ask, so for it every question is a no. With `--exceptions`, the person may also type an exception for a call that they did not ask for.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import posixpath
import secrets
import subprocess
import sys
import threading
from collections.abc import Callable
from concurrent.futures import Future, InvalidStateError
from pathlib import Path
from typing import Any

import yaml

from behest_gate.approval import ApprovalRequest
from behest_gate.audit import AuditLog
from behest_gate.compilers import RuleCompiler
from behest_gate.desk import Desk, Window, show
from behest_gate.draft import program
from behest_gate.exceptions import ExceptionRequest
from behest_gate.gate import Gate, refusal
from behest_gate.models import Manifest, PrivateField, Record, ToolCall, ToolSpec
from behest_gate.owner import OwnerRules
from behest_gate.receipt import preview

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
    if "folder" in raw:
        facts["folder"] = Folder(raw["folder"]["root"], raw["folder"]["arguments"])
    if "owner" in raw:  # rules that hold for every message
        facts["owner"] = OwnerRules(**raw["owner"])
    return manifest, facts


class Folder:
    """People write notes/todo.txt, and a file server wants the whole path. The gate judges the short form, and the call that runs is always this folder and that form."""

    def __init__(self, root: str = "", arguments: dict[str, list[str]] | None = None) -> None:
        self._root, self._arguments = root.replace("\\", "/").rstrip("/"), arguments or {}

    def _short(self, path: Any) -> Any:
        if isinstance(path, list):
            return [self._short(p) for p in path]
        if not isinstance(path, str) or "\0" in path:
            raise ValueError("a path must be a text")
        plain = path.replace("\\", "/")
        if ".." in plain.split("/") or plain.startswith("~"):
            raise ValueError("a path that leads upwards")
        if self._root[1:2] == ":" and plain[1:2] == ":":  # Windows writes its drives in both ways
            plain = self._root[0] + plain[1:]
        if plain == self._root or plain.startswith(self._root + "/"):
            plain = plain[len(self._root) + 1:]
        elif plain.startswith("/") or plain[1:2] == ":":
            raise ValueError("a path outside the folder")
        return posixpath.normpath(plain or ".")

    def message(self, text: str) -> str:
        """The user may write the whole path too."""
        if self._root:
            for whole in (self._root + "/", self._root.replace("/", "\\") + "\\"):
                text = text.replace(whole, "")
        return text

    def judged(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        names = self._arguments.get(tool, ()) if self._root else ()
        return {k: self._short(v) if k in names else v for k, v in arguments.items()}

    def sent(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        def whole(path: Any) -> Any:
            return [whole(p) for p in path] if isinstance(path, list) else self._root if path == "." else f"{self._root}/{path}"

        names = self._arguments.get(tool, ()) if self._root else ()
        return {k: whole(v) if k in names else v for k, v in arguments.items()}


class McpGate:
    def __init__(self, manifest: Manifest, facts: dict[str, Any], request: Callable[[], str], to_client: Send, to_server: Send,
                 audit: AuditLog | None = None, exceptions: bool = False, desk: Desk | None = None) -> None:
        self._exceptions, self._desk, self._folder = exceptions, desk, facts.get("folder", Folder())
        facts = {k: v for k, v in facts.items() if k != "folder"}
        if desk is not None:
            facts["stop"] = lambda stop=facts.get("stop"): desk.stopped() or (stop is not None and stop() is not False)
            desk.previewer = lambda text: preview(RuleCompiler().compile(self._folder.message(text), manifest), manifest)
        self._manifest, self._facts, self._request = manifest, facts, request
        self._to_client, self._to_server, self._audit = to_client, to_server, audit or AuditLog()
        self._users: dict[str, Future[Message]] = {}  # what the person was asked: only the client may answer
        self._servers: dict[str, Future[Message]] = {}  # what the server was asked
        self._reads: dict[Any, str] = {}
        self._lists: set[Any] = set()  # open requests for the list of tools
        self._pinned: dict[str, str] = {}
        self._changed: set[str] = set()
        self._turn, self._can_ask = threading.Lock(), False
        self._calls, self._working, self._given_up = threading.Lock(), None, set()  # a call that the client no longer waits for must not run later
        self._waiting: set[Any] = set()
        self._seen, self.gate = "", Gate(RuleCompiler().compile("", manifest), manifest, audit=self._audit)

    def _ask(self, waiting: dict[str, Future[Message]], send: Send, method: str, params: Message) -> Message:
        number = f"behest-{secrets.token_hex(8)}"
        waiting[number] = Future()
        send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
        try:
            return waiting[number].result(timeout=WAIT_SECONDS)
        finally:
            waiting.pop(number, None)

    def _ended(self) -> bool:
        """Did the user write something new, or the client stop waiting, while the question was open?"""
        return self._mark() != self._seen or self._working in self._given_up

    @staticmethod
    def _settle(waiting: Future[Message] | None, answer: Message) -> None:
        """The first answer counts."""
        with contextlib.suppress(InvalidStateError):
            if waiting is not None:
                waiting.set_result(answer)

    def _approve(self, question: ApprovalRequest) -> bool:
        if self._desk is not None:
            return self._desk.ask(question.text) is True and not self._ended()
        if not self._can_ask:
            return False
        reply = self._ask(self._users, self._to_client, "elicitation/create", {"message": question.text, "requestedSchema": {
            "type": "object", "properties": {"allow": {"type": "boolean", "title": "Allow this call"}}, "required": ["allow"]}})
        if self._ended():
            return False
        answer = reply.get("result", {})
        return answer.get("action") == "accept" and answer.get("content", {}).get("allow") is True

    def _type_out(self, question: ExceptionRequest) -> str:
        if self._desk is not None:
            typed = self._desk.ask(question.text, typing=True)
            return typed if typed is not None and not self._ended() else ""
        if not self._can_ask:
            return ""
        reply = self._ask(self._users, self._to_client, "elicitation/create", {"message": question.text, "requestedSchema": {
            "type": "object", "properties": {"typed": {"type": "string", "title": "What you allow, typed out"}}, "required": ["typed"]}})
        answer = reply.get("result", {})
        if self._ended() or answer.get("action") != "accept":
            return ""
        return answer.get("content", {}).get("typed", "")

    def _turn_now(self) -> tuple[str, str]:
        """The message, and a mark that changes with it. In the desk, the same words sent again are a new message."""
        number, message = self._desk.turn() if self._desk is not None else (0, self._request())
        return message, hashlib.sha256(f"{number}\n{message}".encode()).hexdigest()

    def _mark(self) -> str:
        return self._turn_now()[1]

    def _current(self) -> Gate:
        message, mark = self._turn_now()
        if mark != self._seen:
            self._seen = mark
            private = self.gate.ledger.private_reads
            self.gate = Gate(RuleCompiler().compile(self._folder.message(message), self._manifest), self._manifest, approver=self._approve, audit=self._audit,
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
                done = self._ask(self._servers, self._to_server, "tools/call", {"name": params["name"], "arguments": self._folder.sent(params["name"], arguments), **meta})
                answer.append(done)
                result = done.get("result", {})
                parts = [str(p["text"]) if p.get("type") == "text" else json.dumps(p, ensure_ascii=False) for p in result.get("content", ())]
                if "structuredContent" in result:
                    parts.append(json.dumps(result["structuredContent"], ensure_ascii=False, indent=1))
                text = "\n".join(parts)
                if "error" in done or done["result"].get("isError"):
                    raise RuntimeError(text or "the server reported an error")
                return text

            given, outside = params.get("arguments") or {}, ""
            try:
                given = self._folder.judged(params["name"], given)
            except ValueError as problem:
                outside = str(problem)
            call = ToolCall(tool=params["name"], arguments=given)
            with self._turn:
                self._working = message.get("id")
                if self._working in self._given_up:
                    raise ValueError("the client no longer waits for this call")
                gate = self._current()
                outcome = gate.refuse(call, outside) if outside else gate.run(call, tool)
                if self._desk is not None:
                    self._desk.note(call, outcome)
            if answer:
                reply.update({k: answer[0][k] for k in ("result", "error") if k in answer[0]})
            else:
                reply["result"] = {"content": [{"type": "text", "text": outcome.message}], "isError": True}
        except Exception:  # noqa: BLE001 - an error means refuse
            reply["result"] = {"content": [{"type": "text", "text": refusal("error")}], "isError": True}
        with self._calls:
            self._waiting.discard(message.get("id"))
            gone = message.get("id") in self._given_up
            self._given_up.discard(message.get("id"))
        if not gone:
            self._to_client(reply)

    def _give_up(self, number: Any) -> bool:
        with self._calls:
            if number not in self._waiting:
                return False
            self._given_up.add(number)
        if self._working == number:
            if self._desk is not None:
                self._desk.withdraw()
            for question in list(self._users.values()):
                self._settle(question, {"result": {"action": "cancel"}})
        return True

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
            self._settle(self._users.get(message["id"]), message)
        elif message.get("method") == "tools/call":
            with self._calls:
                self._waiting.add(message.get("id"))
            threading.Thread(target=self._call, args=(message,), daemon=True).start()
        elif message.get("method") == "notifications/cancelled" and self._give_up((message.get("params") or {}).get("requestId")):
            pass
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
            self._settle(waiting, message)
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


def serve(setup: str, request_file: str | None, command: list[str], audit: str | None = None, stop_file: str | None = None, exceptions: bool = False,
          desk_port: int | None = None, browser: bool = True) -> int:
    manifest, facts = load_setup(setup)
    if stop_file:
        facts["stop"] = Path(stop_file).exists
    server = subprocess.Popen(program(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    lock = threading.Lock()

    def writer(stream: Any) -> Send:
        def send(message: Message) -> None:
            with lock:
                stream.write(json.dumps(message, ensure_ascii=False) + "\n")  # written anew, so both sides read the same thing
                stream.flush()
        return send

    def request() -> str:
        path = Path(request_file or "")
        return path.read_text("utf-8") if path.is_file() else ""

    desk = None
    if desk_port is not None:
        desk = Desk(Path(setup).stem)
        request = desk.request
        show(Window(desk, desk_port), browser)

    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    gate = McpGate(manifest, facts, request, writer(sys.stdout), writer(server.stdin), AuditLog(audit), exceptions, desk)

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
