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
import os
import queue
import secrets
import ssl
import sys
import threading
import time
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from behest_gate.adapters.mcp import Folder, McpGate, read_json, read_line
from behest_gate.audit import AuditLog
from behest_gate.desk import MOST_CHARACTERS, Desk
from behest_gate.gate import Outcome
from behest_gate.identity import Access, NotKnown, Person
from behest_gate.links import Hub, Link
from behest_gate.models import ToolCall
from behest_gate.settings import SetupError, exposed, load_setup, lock_path, read_lock

MOST_PEOPLE, OPEN_CALLS, AGENT_HOURS = 1000, 200, 8


class Numbers:
    """Counts for the program that watches this service: how much, never who or what."""

    def __init__(self) -> None:
        self._lock, self._counts = threading.Lock(), Counter[str]()

    def __call__(self, entry: dict[str, Any]) -> None:
        if entry.get("event") == "call":
            with self._lock:
                self._counts["ran" if entry.get("ran") else "stopped"] += 1
                for answer in entry.get("answers") or ():
                    self._counts[f"answer_{answer['answer']}"] += 1

    def text(self, service: Service) -> str:
        with self._lock:
            counts = dict(self._counts)
        with service._lock:
            places = list(service._places.values())
        rows = [("behest_calls_total", "counter", [(f'{{result="{r}"}}', counts.get(r, 0)) for r in ("ran", "stopped")]),
                ("behest_answers_total", "counter", [(f'{{answer="{a}"}}', counts.get(f"answer_{a}", 0)) for a in ("yes", "no", "nobody")]),
                ("behest_people", "gauge", [("", len(places))]),
                ("behest_open_questions", "gauge", [("", sum(len(p.desk.state()["questions"]) for p in places))]),
                ("behest_lost_log_lines_total", "counter", [("", sum(getattr(s, "lost", 0) for s in service.sinks))])]
        return "".join(f"# TYPE {name} {kind}\n" + "".join(f"{name}{label} {value}\n" for label, value in values) for name, kind, values in rows)


class Place:
    """Everything that belongs to one person: message, questions, permissions, what was read, and a tool server of their own."""

    def __init__(self, service: Service, person: Person) -> None:
        self.person, self._service = person, service
        self.agent_key, self.agent_until, self._old_keys = "", 0.0, []  # type: str, float, list[str]
        self.new_agent_key()
        facts = {**service.facts, "user": {"name": person.name, **({"role": person.role} if person.role else {})}}
        self.desk = Desk(service.name, wait=facts["size"]["seconds"])
        self._replies: dict[Any, queue.Queue[dict[str, Any]]] = {}
        self._calls: dict[str, dict[str, Any]] = {}
        self._count, self._lock, self._link = 0, threading.Lock(), None  # type: int, threading.Lock, Any
        session = secrets.token_hex(6)
        log = AuditLog(service.audit, key=service.key, hide=facts["hider"].tree if facts.get("hider") else None, keep_days=facts["log"].get("keep_days"), sinks=(*service.sinks, service.numbers),
                       context=lambda: {"session": session, "rules": facts["version"], "person": person.name, "role": person.role or ""})
        self.gate = McpGate(service.manifest, facts, self.desk.request, self._to_client, self._to_server, log, service.exceptions, self.desk, watch_only=service.watch_only, lock=service.lock)
        log.append("gate started", setup=service.name, watch_only=service.watch_only)

    def new_agent_key(self) -> str:
        """Each message has a key of its own. The one before can still say what happened with a call that was running, and nothing else."""
        self._old_keys = [self.agent_key, *self._old_keys][:3] if self.agent_key else []
        self.agent_key, self.agent_until = "ba_" + secrets.token_urlsafe(32), time.time() + AGENT_HOURS * 3600
        return self.agent_key

    def knows(self, credential: str, only_reports: bool) -> bool:
        good = [self.agent_key] if time.time() < self.agent_until else []
        return any(secrets.compare_digest(k.encode(), credential.encode()) for k in ([*good, *self._old_keys] if only_reports else good))

    def close(self) -> None:
        """Nothing goes on for this person: open questions end, and the tool server stops."""
        self.desk.set_stopped(True)
        with self._lock:
            link, self._link = self._link, None
        if link is not None:
            link.close()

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
        self.numbers = Numbers()
        self._places: dict[str, Place] = {}
        self._lock = threading.Lock()

    def ready(self) -> bool:
        """The access file can be read, and the log can be written."""
        try:
            self.access._fresh()
        except Exception:  # noqa: BLE001 - whatever the reason, nobody could work
            return False
        place = Path(self.audit).resolve() if self.audit else None
        return place is None or os.access(place if place.is_dir() else place.parent, os.W_OK)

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
            place = self._places.get(person.id)
            if place is not None and place.person.role != person.role:  # a new role means new permissions
                self._places.pop(person.id).close()
                place = None
            if place is None:
                self._leave_out_the_gone()
                if len(self._places) >= MOST_PEOPLE:
                    raise NotKnown("too many people at once")
                place = self._places[person.id] = Place(self, person)
            place.person = person  # a fresh login lasts longer
            return place

    def _leave_out_the_gone(self) -> None:
        for number, place in list(self._places.items()):
            if not self.access.still(place.person):
                self._places.pop(number).close()

    def close(self) -> None:
        with self._lock:
            for place in self._places.values():
                place.close()
            self._places.clear()

    def of_agent(self, credential: str, only_reports: bool = False) -> Place:
        with self._lock:
            found = None
            for place in self._places.values():
                if place.knows(credential, only_reports):
                    found = place
            if found is not None and not self.access.still(found.person):
                self._places.pop(found.person.id, None)
                found.close()
                found = None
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
        if self.path in ("/healthz", "/readyz"):  # for the program that watches this service. It learns nothing about people
            ready = self.path == "/healthz" or self.server.service.ready()
            return self._reply(HTTPStatus.OK if ready else HTTPStatus.SERVICE_UNAVAILABLE, {"state": "ok" if ready else "not ready"})

        if self.path == "/metrics":
            raw = self.server.service.numbers.text(self.server.service).encode()
            self.send_response(HTTPStatus.OK)
            for name, value in {"Content-Type": "text/plain; version=0.0.4", "Content-Length": str(len(raw)), "Cache-Control": "no-store"}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(raw)
            return None

        def does() -> None:
            if self.path == "/v1/desk":
                self._reply(HTTPStatus.OK, self.server.service.of_person(self._credential()).desk.state())
            elif self.path.startswith("/v1/calls/"):
                self._reply(HTTPStatus.OK, self.server.service.of_agent(self._credential(), True).call(self.path.rpartition("/")[2]))
            else:
                self._reply(HTTPStatus.METHOD_NOT_ALLOWED if self.path == "/mcp" else HTTPStatus.NOT_FOUND)
        self._work(does)

    def do_POST(self) -> None:
        def does() -> None:
            service, credential = self.server.service, self._credential()
            place = service.of_agent(credential, self.path == "/v1/ran") if self.path in ("/mcp", "/v1/decide", "/v1/ran") else service.of_person(credential)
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
                return self._reply(HTTPStatus.OK, {"can": place.desk.state()["can"], "agent_key": place.new_agent_key()})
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
    finally:
        service.close()
    return 0
