"""Behest as a small web service: for tools over the network, for teams, and for programs that are not written in Python.

    python -m behest_gate serve TOOLS.yaml ACCESS.yaml [--port 8787] [-- SERVER COMMAND]

Two kinds of keys. The person's key (or login token) says what is wanted, answers questions and stops everything. The agent's key, which the service hands out
for each person, can only ask for tool calls. Never give the person's key to the agent.

  person   POST /v1/message {"text"}               what the user typed. Answers with {"can", "agent_key"}
           GET  /v1/desk                           open questions and the last calls
           POST /v1/answer {"id", "value"}         true, false, or the typed text
           POST /v1/stop {"on"}
  agent    POST /mcp                               MCP over HTTP, if a server command was given
           POST /v1/decide {"tool", "arguments"}   {"id", "state": "run" | "wait" | "stopped", "message"}
           GET  /v1/calls/<id>                     the same again, after "wait"
           POST /v1/ran {"id", "result" | "error"} what happened, so that later calls are judged with it
"""

from __future__ import annotations

import json
import queue
import secrets
import ssl
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from behest_gate.adapters.mcp import Folder, McpGate, read_json, read_line
from behest_gate.audit import AuditLog
from behest_gate.desk import MOST_CHARACTERS, Desk
from behest_gate.gate import Outcome
from behest_gate.identity import Access, NotKnown, Person
from behest_gate.links import Hub, Link
from behest_gate.models import ToolCall
from behest_gate.settings import SetupError, exposed, load_setup, lock_path, read_lock

MOST_PEOPLE, OPEN_CALLS = 1000, 200


class Place:
    """Everything that belongs to one person: message, questions, permissions, what was read, and a tool server of their own."""

    def __init__(self, service: Service, person: Person) -> None:
        self.agent_key, self.person, self._service = "ba_" + secrets.token_urlsafe(32), person, service
        facts = {**service.facts, "user": {"name": person.name, **({"role": person.role} if person.role else {})}}
        self.desk = Desk(service.name, wait=facts["size"]["seconds"])
        self._replies: dict[Any, queue.Queue[dict[str, Any]]] = {}
        self._calls: dict[str, dict[str, Any]] = {}
        self._count, self._lock, self._link = 0, threading.Lock(), None  # type: int, threading.Lock, Any
        session = secrets.token_hex(6)
        log = AuditLog(service.audit, key=service.key, hide=facts["hider"].tree if facts.get("hider") else None, keep_days=facts["log"].get("keep_days"), sinks=service.sinks,
                       context=lambda: {"session": session, "rules": facts["version"], "person": person.name, "role": person.role or ""})
        self.gate = McpGate(service.manifest, facts, self.desk.request, self._to_client, self._to_server, log, service.exceptions, self.desk, watch_only=service.watch_only, lock=service.lock)
        log.append("gate started", setup=service.name, watch_only=service.watch_only)

    # --- MCP over HTTP ------------------------------------------------------------------

    def _to_server(self, message: dict[str, Any]) -> None:
        with self._lock:
            if self._link is None:
                self._link = self._service.connect(self.gate)
        self._link.send(message)

    def _to_client(self, message: dict[str, Any]) -> None:
        waiting = self._replies.get(message.get("id")) if "method" not in message else None
        if waiting is not None:
            waiting.put(message)

    def mcp(self, message: Any) -> dict[str, Any] | None:
        """One message in, one reply out. A client of the older version cannot be asked this way, so its questions go to the desk like all others."""
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "send one request at a time, that can be read in one way only"}}
        if "id" not in message:
            self.gate.from_client(message)
            return None
        with self._lock:
            self._count += 1
            mine = f"http-{self._count}"
        waiting = self._replies[mine] = queue.Queue()
        try:
            self.gate.from_client({**message, "id": mine})
            return {**waiting.get(timeout=2 * self._service.facts["size"]["seconds"] + 5), "id": message["id"]}
        except queue.Empty:
            return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32000, "message": "no answer in time"}}
        finally:
            self._replies.pop(mine, None)

    # --- for other languages ------------------------------------------------------------

    def decide(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        number = secrets.token_hex(12)
        state: dict[str, Any] = {"id": number, "state": "wait", "message": "The user is asked.", "done": threading.Event()}
        with self._lock:
            for old in [n for n, c in self._calls.items() if c["state"] in ("stopped", "over")][: max(0, len(self._calls) - OPEN_CALLS)]:
                del self._calls[old]
            if len(self._calls) >= 2 * OPEN_CALLS:
                raise ValueError("too many open calls: report with /v1/ran what happened")
            self._calls[number] = state

        def work() -> None:
            opened = self.gate.open(number, ToolCall(tool=tool, arguments=arguments))
            if isinstance(opened, Outcome):
                state.update(state="stopped", message=opened.message)
            else:
                state.update(state="run", message="", opened=opened)
            state["done"].set()

        threading.Thread(target=work, daemon=True).start()
        return self.call(number, 0.5)

    def call(self, number: str, seconds: float = 25) -> dict[str, Any]:
        state = self._calls[number]
        state["done"].wait(seconds)
        return {k: state[k] for k in ("id", "state", "message")}

    def ran(self, number: str, body: dict[str, Any]) -> None:
        with self._lock:
            state = self._calls[number]
            if state["state"] != "run":
                raise ValueError("this call was not allowed, or was reported before")
            state["state"] = "over"
        self.gate.close(state.pop("opened"), body.get("result"), body.get("error"))


class Service:
    def __init__(self, setup: str, access: Access, command: list[str], audit: str | None = None, key: str | None = None, watch_only: bool = False, sinks: tuple[Any, ...] = (),
                 exceptions: bool = False) -> None:
        self.manifest, self.facts = load_setup(setup)
        self.lock, self.access, self._command = read_lock(setup), access, command
        self.audit, self.key, self.watch_only, self.sinks, self.name, self.exceptions = audit, key, watch_only, sinks, str(setup), exceptions
        from behest_gate.remote import asks

        self.facts["asks"] = asks(self.facts.get("approvals"))
        self._places: dict[str, Place] = {}
        self._lock = threading.Lock()

    def connect(self, gate: McpGate) -> Any:
        if "servers" in self.facts:
            return Hub(self.facts["servers"], gate.from_server, gate.server_died)
        if not self._command:
            raise RuntimeError("no tool server was given")
        return Link(self._command, self.facts["environment"], gate.from_server, gate.server_died)

    @property
    def has_server(self) -> bool:
        return bool(self._command) or "servers" in self.facts

    def of_person(self, credential: str) -> Place:
        person = self.access.person(credential)
        with self._lock:
            place = self._places.get(person.name)
            if place is None or place.person != person:  # a new role means new permissions
                if len(self._places) >= MOST_PEOPLE:
                    raise NotKnown("too many people at once")
                place = self._places[person.name] = Place(self, person)
            return place

    def of_agent(self, credential: str) -> Place:
        with self._lock:
            found = None
            for place in self._places.values():
                if secrets.compare_digest(place.agent_key.encode(), credential.encode()):
                    found = place
        if found is None:
            raise NotKnown("this key is not known")
        return found


class _Handler(BaseHTTPRequestHandler):
    server: Web
    timeout = 60
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "Behest", ""

    def log_message(self, *_: Any) -> None:
        """The audit log says more."""

    def _reply(self, status: int, body: Any = None) -> None:
        raw = b"" if body is None else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        for name, value in {"Content-Type": "application/json", "Content-Length": str(len(raw)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def _credential(self) -> str:
        kind, _, value = self.headers.get("Authorization", "").partition(" ")
        if kind.casefold() != "bearer" or not value.strip():
            raise NotKnown("send your key: Authorization: Bearer ...")
        return value.strip()

    def _body(self) -> str:
        length = int(self.headers.get("Content-Length", ""))
        if not 0 < length <= self.server.service.facts["size"]["message"]:
            raise ValueError("the message is empty or too long")
        return self.rfile.read(length).decode("utf-8")

    def _work(self, does: Any) -> None:
        if self.headers.get("Origin") is not None or self.headers.get("Host") not in self.server.names:  # no web page has any business here
            self.close_connection = True
            return self._reply(HTTPStatus.FORBIDDEN, {"error": "web pages may not call this service, and the name in the address must be the one it was started with"})
        try:
            does()
        except NotKnown as problem:
            self.close_connection = True
            time.sleep(0.2)
            self._reply(HTTPStatus.UNAUTHORIZED, {"error": str(problem)})
        except KeyError as problem:
            self._reply(HTTPStatus.NOT_FOUND, {"error": f"{problem} is missing or not known"})
        except (ValueError, TypeError, RecursionError) as problem:
            self.close_connection = True
            self._reply(HTTPStatus.BAD_REQUEST, {"error": str(problem)[:300]})
        except OSError:
            self.close_connection = True

    def do_GET(self) -> None:
        def does() -> None:
            if self.path == "/v1/desk":
                self._reply(HTTPStatus.OK, self.server.service.of_person(self._credential()).desk.state())
            elif self.path.startswith("/v1/calls/"):
                self._reply(HTTPStatus.OK, self.server.service.of_agent(self._credential()).call(self.path.rpartition("/")[2]))
            else:
                self._reply(HTTPStatus.METHOD_NOT_ALLOWED if self.path == "/mcp" else HTTPStatus.NOT_FOUND)
        self._work(does)

    def do_POST(self) -> None:
        def does() -> None:
            service, credential = self.server.service, self._credential()
            place = service.of_agent(credential) if self.path in ("/mcp", "/v1/decide", "/v1/ran") else service.of_person(credential)
            text = self._body()
            body = read_line(text) if self.path == "/mcp" else read_json(text)
            if self.path == "/mcp":
                if not service.has_server:
                    raise ValueError("this service was started without a tool server")
                reply = place.mcp(body)
                return self._reply(HTTPStatus.ACCEPTED if reply is None else HTTPStatus.OK, reply)
            if not isinstance(body, dict):
                raise ValueError("send one JSON object")
            if self.path == "/v1/decide":
                if not isinstance(body["tool"], str) or not isinstance(body.get("arguments", {}), dict):
                    raise ValueError("tool is a text, and arguments are an object")
                return self._reply(HTTPStatus.OK, place.decide(body["tool"], body.get("arguments", {})))
            if self.path == "/v1/ran":
                place.ran(str(body["id"]), body)
            elif self.path == "/v1/message":
                if not isinstance(body["text"], str) or len(body["text"]) > MOST_CHARACTERS:
                    raise ValueError("text must be a text, and not too long")
                place.desk.set_request(body["text"])
                return self._reply(HTTPStatus.OK, {"can": place.desk.state()["can"], "agent_key": place.agent_key})
            elif self.path == "/v1/answer":
                if not place.desk.answer(str(body["id"]), body["value"]):
                    return self._reply(HTTPStatus.CONFLICT, {"error": "this question is no longer open"})
            elif self.path == "/v1/stop":
                if not isinstance(body["on"], bool):
                    raise ValueError("on is true or false")
                place.desk.set_stopped(body["on"])
            else:
                return self._reply(HTTPStatus.NOT_FOUND)
            self._reply(HTTPStatus.OK, {})
        self._work(does)

    def do_DELETE(self) -> None:
        self._reply(HTTPStatus.METHOD_NOT_ALLOWED)


class Web(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, service: Service, host: str = "127.0.0.1", port: int = 0, names: tuple[str, ...] = (), certificate: str | None = None, key: str | None = None) -> None:
        if host not in ("127.0.0.1", "localhost") and not (certificate and key):
            raise SetupError("keys would travel in the open: give --certificate and --certificate-key, or put a proxy with TLS on this computer in front")
        super().__init__((host, port), _Handler)
        self.service = service
        own = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        self.names = {*own, *names}
        if certificate:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(certificate, key)
            self.socket = context.wrap_socket(self.socket, server_side=True, do_handshake_on_connect=False)

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A client that hangs up is no news."""


def main(options: Any, command: list[str], sinks: tuple[Any, ...] = ()) -> int:
    service = Service(options.tools, Access(options.access), command, options.audit, options.key, options.watch, sinks, options.exceptions)
    if lies := exposed([options.tools, lock_path(options.tools), options.access, options.audit, options.key], command, service.facts.get("folder", Folder()).root):
        raise SetupError(f"{', '.join(lies)} lies in a folder that the tool server can write to. Move it to another folder")
    web = Web(service, options.host, options.port, tuple(options.name_in_address or ()), options.certificate, options.certificate_key)
    print(f"Behest listens on {options.host}:{web.server_port}", file=sys.stderr, flush=True)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
