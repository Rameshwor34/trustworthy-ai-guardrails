"""Stands between an agent and any MCP tool server. The agent sees the tools that were declared, and every call passes the gate.

    python -m behest_gate mcp tools.yaml --desk -- SERVER COMMAND
    python -m behest_gate mcp tools.yaml --request-file message.txt -- SERVER COMMAND

MCP does not carry the user's own message. With `--desk` the person writes it in a page on this computer, which also shows the questions and has
a stop button, so this works with every client. Otherwise the program that runs the agent writes the message to the request file before the agent
starts to work. A changed message means a new contract. Without the desk, questions go to the person through MCP's elicitation, in the way of the
client's own version (2025 and older: a request; 2026-07-28: an "input required" answer). A client without it cannot ask, so for it every question is a no.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import math
import secrets
import sys
import threading
from collections.abc import Callable
from concurrent.futures import Future, InvalidStateError
from concurrent.futures import TimeoutError as Waited
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from behest_gate.approval import ApprovalRequest, NobodyToAsk
from behest_gate.audit import AuditLog
from behest_gate.compilers import RuleCompiler
from behest_gate.desk import Desk, Window, show
from behest_gate.exceptions import ExceptionRequest
from behest_gate.gate import Gate, Outcome, refusal
from behest_gate.ledger import Structured
from behest_gate.links import Hub, Link, ServerGone
from behest_gate.models import Contract, Decision, Manifest, Reason, ToolCall
from behest_gate.paths import Folder
from behest_gate.receipt import preview
from behest_gate.settings import (
    BETWEEN,
    GATE_FACTS,
    SIZE,
    SetupError,
    exposed,
    gives_orders,
    load_setup,
    lock_path,
    read_lock,
    tool_print,
)
from behest_gate.suggest import sentence

__all__ = ["Folder", "McpGate", "load_setup", "read_line", "serve"]
Message = dict[str, Any]
Send = Callable[[Message], None]
_FOR_THE_CLIENT = {"ping", "roots/list"}  # a server that asks the person or the model something would speak in the gate's place
_FIELDS = {"jsonrpc", "id", "method", "params", "result", "error"}
# What a client may send. Everything else is refused: a method that nobody here knows could do anything.
_QUIET = {"initialize", "notifications/initialized", "notifications/cancelled", "notifications/progress", "notifications/roots/list_changed", "ping",
          "server/discover", "tools/list", "logging/setLevel", "subscriptions/listen"}
_TEXTS = {"resources/list", "resources/templates/list", "resources/read", "resources/subscribe", "resources/unsubscribe", "prompts/list", "prompts/get"}
_FROM_THE_SERVER = {"notifications/progress", "notifications/message", "notifications/cancelled", "notifications/tools/list_changed", "notifications/prompts/list_changed",
                    "notifications/resources/list_changed", "notifications/resources/updated", "notifications/subscriptions/acknowledged"}
_META = "io.modelcontextprotocol/"
_LOG = logging.getLogger("behest")


def read_line(line: str) -> Any:
    """One MCP message."""
    message = read_json(line)
    if isinstance(message, dict) and not set(message) <= _FIELDS:
        raise ValueError("an unknown field, or a known one in other letters")
    return message


def read_json(line: str) -> Any:
    """What two programs could read in two ways is no message: the server might run what the gate did not see."""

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
    return message


class ToolChanged(ValueError):
    """The description or the arguments of a tool are no longer what a person has read."""


@dataclass
class _Now:
    """The call that a thread is working on."""

    number: Any = None  # the client's number for it; a new one after an "input required" answer
    mark: str = ""
    modern: bool = False  # 2026-07-28 and later: each request says who asks, and nobody is asked out of nowhere
    can_ask: bool = False
    call: str = ""
    silent: bool = False  # the client has its answer already


class McpGate:
    def __init__(self, manifest: Manifest, facts: dict[str, Any], request: Callable[[], str], to_client: Send, to_server: Send, audit: AuditLog | None = None,
                 exceptions: bool = False, desk: Desk | None = None, *, watch_only: bool = False, lock: dict[str, Any] | None = None,
                 reload: Callable[[], tuple[Manifest, dict[str, Any]] | None] | None = None) -> None:
        self._exceptions, self._desk, self._watch_only, self._reload = exceptions, desk, watch_only, reload
        self._request, self._to_client, self._to_server = request, to_client, to_server
        self._stop_given = facts.get("stop")
        self._take_setup(manifest, facts)
        self._audit = audit or AuditLog()
        self._users: dict[str, Future[Message]] = {}  # what the person was asked: only the client may answer
        self._servers: dict[str, Future[Message]] = {}  # what the server was asked
        self._held: dict[str, tuple[Future[Message], _Now]] = {}  # questions that a new client answers by asking again
        self._reads: dict[Any, str] = {}
        self._passed: set[Any] = set()  # requests of the client that the server has not answered yet
        self._lists: set[Any] = set()  # open requests for the list of tools
        self._resource_lists: set[Any] = set()
        self._offered: set[str] = set()  # the resources that the server itself has named
        self._locked: dict[str, Any] = (lock or {}).get("tools", {})
        self._pinned: dict[str, str] = {n: tool_print(t) for n, t in self._locked.items()}
        self._has_lock, self._looked, self._version = lock is not None, False, (lock or {}).get("server", {}).get("version")
        self._changed: set[str] = set()
        self._turn, self._can_ask, self._modern = threading.Lock(), False, False
        self._look = threading.Lock()
        self._calls = threading.Lock()
        self._given_up: set[Any] = set()  # a call that the client no longer waits for must not run later
        self._waiting: set[Any] = set()
        self._local = threading.local()
        self._said: list[str] = []  # the user's own messages, for "yes, do that"
        self._ran: set[str] = set()
        self._seen, self.gate = "", Gate(RuleCompiler().compile("", manifest), manifest, audit=self._audit)

    def _take_setup(self, manifest: Manifest, facts: dict[str, Any]) -> None:
        self._manifest, self._setup = manifest, facts
        self._folder, self._size = facts.get("folder", Folder()), facts.get("size", SIZE)
        self._hide = facts["hider"] if facts.get("hider") and facts.get("hide_from_agent", True) else None
        self._facts = {k: v for k, v in facts.items() if k in GATE_FACTS}
        self._facts["stop"] = self._stopped
        owner, user = facts.get("owner"), facts.get("user") or {}
        if owner is not None and user:
            self._facts["owner"] = owner.for_person(user.get("name", ""), user.get("role"))
        if self._desk is not None:
            self._desk.previewer = lambda text: preview(self._contract([*self._said, text]), manifest)

    def _stopped(self) -> bool:
        return (self._desk is not None and self._desk.stopped()) or (self._stop_given is not None and self._stop_given() is not False)

    # --- asking the person ------------------------------------------------------------

    @property
    def _now(self) -> _Now:
        return getattr(self._local, "now", None) or _Now(mark=self._seen, can_ask=self._can_ask)

    def _ask(self, waiting: dict[str, Future[Message]], send: Send, method: str, params: Message) -> Message:
        number = f"behest-{secrets.token_hex(8)}"
        waiting[number] = Future()
        try:
            send({"jsonrpc": "2.0", "id": number, "method": method, "params": params})
            return waiting[number].result(timeout=self._size["seconds"])
        finally:
            waiting.pop(number, None)

    def _ended(self) -> bool:
        """Did the user write something new, or the client stop waiting, while the question was open?"""
        return self._mark() != self._now.mark or self._now.number in self._given_up

    @staticmethod
    def _settle(waiting: Future[Message] | None, answer: Message) -> None:
        """The first answer counts."""
        with contextlib.suppress(InvalidStateError):
            if waiting is not None:
                waiting.set_result(answer)

    def _elicit(self, text: str, name: str, kind: str, title: str) -> Any:
        """One field, filled in by the person. None if they said no."""
        now = self._now
        if not now.can_ask:
            raise NobodyToAsk
        params = {"message": text, "requestedSchema": {"type": "object", "properties": {name: {"type": kind, "title": title}}, "required": [name]}}
        try:
            if now.modern:
                state, future = secrets.token_hex(16), Future()  # type: str, Future[Message]
                self._held[state] = (future, now)
                answered, now.silent = now.number, True
                with self._calls:
                    self._waiting.discard(answered)
                self._to_client({"jsonrpc": "2.0", "id": answered, "result": {"resultType": "input_required", "requestState": state, "inputRequests": {
                    "behest": {"method": "elicitation/create", "params": {"mode": "form", **params}}}}})
                try:
                    answer = future.result(timeout=self._size["seconds"])
                finally:
                    self._held.pop(state, None)
            else:
                answer = self._ask(self._users, self._to_client, "elicitation/create", params).get("result", {})
        except Waited:
            raise NobodyToAsk from None
        if self._ended() or not isinstance(answer, dict) or answer.get("action") != "accept":
            return None
        return (answer.get("content") or {}).get(name)

    def _approve(self, question: ApprovalRequest) -> bool:
        if self._desk is not None:
            said = self._desk.ask(question.text, key=self._now.number)
            if said is None and not self._ended() and not self._stopped():
                raise NobodyToAsk  # nobody came in time
            return said is True and not self._ended()
        return self._elicit(question.text, "allow", "boolean", "Allow this call") is True

    def _type_out(self, question: ExceptionRequest) -> str:
        if self._desk is not None:
            typed = self._desk.ask(question.text, typing=True, key=self._now.number)
            return typed if typed is not None and not self._ended() else ""
        try:
            typed = self._elicit(question.text, "typed", "string", "What you allow, typed out")
        except NobodyToAsk:
            return ""
        return typed if isinstance(typed, str) else ""

    # --- the contract -----------------------------------------------------------------

    def _turn_now(self) -> tuple[str, str]:
        """The message, and a mark that changes with it. In the desk, the same words sent again are a new message."""
        number, message = self._desk.turn() if self._desk is not None else (0, self._request())
        return message, hashlib.sha256(f"{number}\n{message}".encode()).hexdigest()

    def _hint(self, call: ToolCall, outcome: Outcome) -> str:
        """For the user's page only: the agent must not learn which words would have opened the gate."""
        with contextlib.suppress(Exception):
            return "" if outcome.ran else sentence(call, outcome.decision, self.gate.contract, self._manifest, self.gate.ledger)
        return ""

    def _contract(self, said: list[str]) -> Contract:
        return RuleCompiler().compile_talk([self._folder.message(text) for text in said[-10:]], self._manifest)

    def _mark(self) -> str:
        return self._turn_now()[1]

    def _current(self) -> Gate:
        message, mark = self._turn_now()
        if mark != self._seen:
            if self._reload is not None and (fresh := self._reload()) is not None:
                self._take_setup(*fresh)
            self._seen = mark
            private, before, self._ran = self.gate.ledger.private_reads, self.gate.ledger, self._ran | self.gate.ran
            self._said = [*self._said, message][-10:]
            remote = self._setup.get("asks") or {}
            self.gate = Gate(self._contract(self._said), self._manifest, approver=remote.get("approver", self._approve), audit=self._audit,
                             exceptions=remote.get("typist", self._type_out) if self._exceptions else None, typist=remote.get("typist", self._type_out),
                             second=remote.get("second"), watch_only=self._watch_only, most_text=self._size.get("outgoing"), **self._facts)
            if self.gate.contract.recalled:
                self.gate.ran |= self._ran  # what was done is done: "yes" does not do it twice
            self.gate.ledger.remember(private, before)  # permissions end with the message, but what was seen was seen
            if message.strip() and self._setup.get("log", {}).get("messages", True):
                self._audit.append("message", text=message, allows=[g.tool for g in self.gate.contract.grants])
        return self.gate

    # --- calls ------------------------------------------------------------------------

    def _meta(self, params: Message, modern: bool) -> Message:
        """Nothing goes on that was not judged. A new server needs to hear the version, and that nobody here answers its questions."""
        given = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        assert given is not None
        meta: Message = {}
        if isinstance(given.get("progressToken"), (str, int)):
            meta["progressToken"] = given["progressToken"]
        if modern:
            meta |= {_META + "protocolVersion": given.get(_META + "protocolVersion"), _META + "clientCapabilities": {}, _META + "clientInfo": {"name": "behest", "version": "1"}}
        return {"_meta": meta} if meta else {}

    def _look_at_tools(self, meta: Message) -> None:
        """Before the first call: is every tool still the one that a person has read?"""
        with self._look:
            if self._looked or not self._has_lock:
                return
            cursor, pages = None, 0
            while pages < 50:
                answer = self._ask(self._servers, self._to_server, "tools/list", {**({"cursor": cursor} if cursor else {}), **meta})
                self._check_version(answer.get("result"))
                self._check_list(answer.get("result"))
                cursor, pages = (answer.get("result") or {}).get("nextCursor"), pages + 1
                if not cursor:
                    break
            self._looked = True

    def _cut(self, result: Any) -> Any:
        """Hide what the setup names, and keep the size within its limit."""
        if not isinstance(result, dict):
            return result
        if self._hide:
            result = self._hide.tree(result)
        room = self._size["result"]
        for part in result.get("content", ()) if isinstance(result.get("content"), list) else ():
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                if len(part["text"]) > room:
                    part["text"] = part["text"][:max(room, 0)] + f"\n[Behest cut this text: it is longer than {self._size['result']} characters]"
                room -= len(part["text"])
        if len(json.dumps(result, ensure_ascii=False, default=str)) > 4 * self._size["result"] + 1000:
            raise RuntimeError("the answer of the tool is too large")
        return result

    def _call(self, message: Message) -> None:
        reply: Message = {"jsonrpc": "2.0"}
        now = self._local.now = _Now(message.get("id"))
        try:
            params = message["params"]
            given_meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
            now.modern = _META + "protocolVersion" in given_meta
            now.can_ask = isinstance(given_meta.get(_META + "clientCapabilities"), dict) and "elicitation" in given_meta[_META + "clientCapabilities"] if now.modern else self._can_ask
            now.call = _same_call(params)
            meta = self._meta(params, now.modern)
            answer: list[Message] = []
            self._look_at_tools(self._meta({"_meta": {x: y for x, y in given_meta.items() if x != "progressToken"}}, now.modern))
            if params["name"] in self._changed:
                raise ToolChanged("this tool is no longer the one that a person has read")

            def tool(**arguments: Any) -> str:
                try:
                    done = self._ask(self._servers, self._to_server, "tools/call", {"name": params["name"], "arguments": self._folder.sent(params["name"], arguments), **meta})
                except Waited:
                    raise RuntimeError("the tool server gave no answer in time. The call may have run") from None
                if isinstance(done.get("result"), dict) and done["result"].get("resultType") == "input_required":
                    done = {"result": {"content": [{"type": "text", "text": "The tool server wanted to ask the user something. Behest does not pass that on."}], "isError": True}}
                if "result" in done:
                    done["result"] = self._cut(done["result"])
                answer.append(done)
                result = done.get("result", {})
                parts = [str(p["text"]) if p.get("type") == "text" else json.dumps(p, ensure_ascii=False) for p in result.get("content", ())]
                if "structuredContent" in result:
                    parts.append(json.dumps(result["structuredContent"], ensure_ascii=False, indent=1))
                self._offer(result)
                text = "\n".join(parts)
                if "error" in done or done["result"].get("isError"):
                    raise RuntimeError(text or "the server reported an error")
                data = result.get("structuredContent")
                return text if data is None else Structured.of(text, data)

            given, outside = params.get("arguments") or {}, ""
            try:
                given = self._folder.judged(params["name"], given)
            except ValueError as problem:
                outside = str(problem)
            call = ToolCall(tool=params["name"], arguments=given)
            with self._turn:
                if now.number in self._given_up:
                    raise ValueError("the client no longer waits for this call")
                gate = self._current()
                now.mark = self._seen
            outcome = gate.refuse(call, outside) if outside else gate.run(call, tool)
            if self._desk is not None:
                self._desk.note(call, outcome, self._hint(call, outcome))
            if answer:
                reply.update({k: answer[0][k] for k in ("result", "error") if k in answer[0]})
            else:
                reply["result"] = {"content": [{"type": "text", "text": outcome.message}], "isError": True}
        except Exception as problem:  # noqa: BLE001 - an error means refuse
            _LOG.info("refused after %s: %s", type(problem).__name__, problem)
            reply["result"] = {"content": [{"type": "text", "text": str(problem) if isinstance(problem, ServerGone) else refusal("tool_changed" if isinstance(problem, ToolChanged) else "error")}], "isError": True}
        if now.modern and isinstance(reply.get("result"), dict):
            reply["result"].setdefault("resultType", "complete")
        with self._calls:
            self._waiting.discard(now.number)
            gone = now.number in self._given_up or now.silent
            self._given_up.discard(now.number)
        if not gone:
            self._to_client({**reply, "id": now.number})

    # --- for a program that runs the tool itself ---------------------------------------

    def open(self, number: str, call: ToolCall) -> Any:
        """Decide, and ask if needed. Returns a refusal, or what `close` needs after the tool has run."""
        now = self._local.now = _Now(number)
        try:
            outside = ""
            try:
                call = ToolCall(tool=call.tool, arguments=self._folder.judged(call.tool, call.arguments))
            except ValueError as problem:
                outside = str(problem)
            with self._turn:
                gate = self._current()
                now.mark = self._seen
            opened = gate.refuse(call, outside) if outside else gate.open(call)
        except Exception as problem:  # noqa: BLE001 - an error means refuse
            _LOG.info("refused after %s: %s", type(problem).__name__, problem)
            return Outcome(False, Decision(verdict="deny", reasons=(Reason(code="error"),)), message=refusal("error"))
        if isinstance(opened, Outcome):
            if self._desk is not None:
                self._desk.note(call, opened, self._hint(call, opened))
            return opened
        return gate, opened

    def close(self, opened: Any, result: Any = None, error: str | None = None) -> None:
        gate, inner = opened
        outcome = gate.failed(inner, RuntimeError(str(error))) if error is not None else gate.done(inner, result)
        if self._desk is not None:
            self._desk.note(inner[0], outcome)

    def _again(self, message: Message) -> bool:
        """A new client answers a question by sending the same call again, with the answer in it."""
        params = message.get("params")
        state = params.get("requestState") if isinstance(params, dict) else None
        if not isinstance(state, str) or state not in self._held:
            for future, now in list(self._held.values()):  # the client gave the question up and starts again
                if now.call == _same_call(params):
                    self._settle(future, {"action": "cancel"})
            return False
        future, now = self._held[state]
        if _same_call(params) != now.call or future.done():
            self._settle(future, {"action": "cancel"})  # another call is judged from the beginning
            return False
        with self._calls:
            self._waiting.add(message.get("id"))
            now.number, now.silent = message.get("id"), False
        answers = params.get("inputResponses")  # type: ignore[union-attr]
        self._settle(future, answers.get("behest", {}) if isinstance(answers, dict) else {})
        return True

    def _give_up(self, number: Any) -> bool:
        with self._calls:
            if number not in self._waiting:
                return False
            self._given_up.add(number)
        if self._desk is not None:
            self._desk.withdraw(number)
        for question in list(self._users.values()):
            self._settle(question, {"result": {"action": "cancel"}})
        return True

    # --- lists and texts --------------------------------------------------------------

    def _check_version(self, result: Any) -> None:
        """An update can change what a tool does while its description stays the same."""
        if not isinstance(result, dict) or self._version is None:
            return
        about = result.get("serverInfo") or (result.get("_meta") or {}).get(_META + "serverInfo") if isinstance(result.get("_meta") or {}, dict) else None
        if not isinstance(about, dict):
            return
        pairs = [(f"{n}{BETWEEN}", old, about["behind"].get(n, old)) for n, old in self._version.items()] if isinstance(self._version, dict) and isinstance(about.get("behind"), dict) else [("", self._version, about.get("version"))]
        for start, old, new in pairs:
            if old != new:
                for name in [t for t in self._manifest.tools if t.startswith(start)]:
                    self._change(name, f"the tool server was version {str(old)[:40]} when a person looked at it, and is now {str(new)[:40]}")

    def _check_list(self, result: Any) -> None:
        """Show only declared tools, as a person has read them, and only as long as they stay what they were."""
        if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
            return
        shown = []
        for tool in result["tools"]:
            name = tool.get("name") if isinstance(tool, dict) else None
            if name not in self._manifest.tools:
                continue
            print_ = tool_print(tool)
            if self._has_lock and name not in self._pinned:
                self._change(name, "a person has not read this tool yet")
            elif self._pinned.setdefault(name, print_) != print_:
                self._change(name, "its description or its arguments are not what they were")
            if name not in self._changed:
                shown.append(tool if self._has_lock else _quiet(tool))
        result["tools"] = shown

    def _change(self, name: str, why: str) -> None:
        if name not in self._changed:
            self._changed.add(name)
            _LOG.warning("%s is hidden: %s", name, why)
            with contextlib.suppress(Exception):
                self._audit.append("tool hidden", tool=name, why=why)
            if self._desk is not None:
                self._desk.say(f"The tool {name} is switched off, because {why}. Look at it with `python -m behest_gate read`.")

    def _offer(self, value: Any) -> None:
        """Remember each address that the server itself has named."""
        if isinstance(value, dict):
            if isinstance(value.get("uri"), str) and len(self._offered) < 100_000:
                self._offered.add(value["uri"])
            for inner in value.values():
                self._offer(inner)
        elif isinstance(value, list):
            for inner in value:
                self._offer(inner)

    def _no(self, message: Message, why: str) -> None:
        with contextlib.suppress(Exception):
            self._audit.append("request refused", method=str(message.get("method"))[:80], why=why)
        if "id" in message:
            self._to_client({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601 if "not known" in why else -32000, "message": f"Blocked by policy: {why}."}})

    def _text(self, message: Message) -> bool:
        """Resources and prompts: they only bring text, and still pass the stop, the rules and the log."""
        method, params = message["method"], message.get("params") if isinstance(message.get("params"), dict) else {}
        assert params is not None
        if self._setup.get("resources") == "none":
            self._no(message, "resources and prompts are switched off")
            return False
        about = str(params.get("uri") or params.get("name") or "")
        if method in ("resources/read", "resources/subscribe") and self._setup.get("resources", "all") == "listed" and about not in self._offered:
            self._no(message, "the server has not offered this resource")  # an address that the agent makes up can carry data out
            return False
        if method in ("resources/read", "prompts/get"):
            try:
                self._audit.append("text requested", method=method, about=about)
            except Exception:  # noqa: BLE001 - nothing runs without a record
                self._no(message, "the log cannot be written")
                return False
            if self._desk is not None:
                self._desk.note(ToolCall(tool=method, arguments={"about": about}), Outcome(True, Decision(verdict="allow", reasons=(Reason(code="read"),))))
            self._reads[message.get("id")] = about
        if method in ("resources/list", "resources/templates/list"):
            self._resource_lists.add(message.get("id"))
        return True

    # --- the two sides ----------------------------------------------------------------

    def from_client(self, message: Any) -> None:
        if not isinstance(message, dict):  # a batch could carry a tool call past the gate
            self._to_client({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "send one message at a time, that can be read in one way only"}})
            return
        method = message.get("method")
        if "method" not in message:
            if message.get("id") in self._users:
                self._settle(self._users.get(message["id"]), message)
            elif message.get("id") in self._servers or not str(message.get("id", "")).startswith("behest-"):
                self._pass_on(message)  # an answer to a ping of the server
        elif method == "tools/call":
            if self._again(message):
                return
            with self._calls:
                busy = len(self._waiting) >= self._size["calls"]
                if not busy:
                    self._waiting.add(message.get("id"))
            if busy:
                self._to_client({"jsonrpc": "2.0", "id": message.get("id"), "result": {"content": [{"type": "text", "text": "Too many calls at once. Wait for an answer first."}], "isError": True, "resultType": "complete"}})
                return
            threading.Thread(target=self._call, args=(message,), daemon=True).start()
        elif method == "notifications/cancelled" and self._give_up((message.get("params") or {}).get("requestId")):
            pass
        elif method in _TEXTS:
            if self._stopped():
                self._no(message, "the user has stopped all actions")
            elif self._text(message):
                self._pass_on(message)
        elif method in _QUIET:
            if method == "initialize":
                self._can_ask = "elicitation" in message.get("params", {}).get("capabilities", {})
            if method == "tools/list":
                self._lists.add(message.get("id"))
            self._pass_on(message)
        else:
            self._no(message, "this method is not known here")

    def _pass_on(self, message: Message) -> None:
        params = message.get("params")
        if isinstance(params, dict) and isinstance(params.get("_meta"), dict) and _META + "clientCapabilities" in params["_meta"]:
            message = {**message, "params": {**{k: v for k, v in params.items() if k not in ("inputResponses", "requestState")}, "_meta": {**params["_meta"], _META + "clientCapabilities": {}}}}
        if "id" in message and "method" in message:
            self._passed.add(message["id"])
        try:
            self._to_server(message)
        except ServerGone as gone:
            self._passed.discard(message.get("id"))
            if "id" in message and "method" in message:
                self._to_client({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32000, "message": str(gone)}})

    def server_died(self) -> None:
        """Whoever waits gets an answer now, and the tools are looked at again before the next call."""
        self._looked = False
        for waiting in list(self._servers.values()):
            self._settle(waiting, {"result": {
                "content": [{"type": "text", "text": "The tool server has stopped. This call may have run or not. Look before you try again."}], "isError": True}})
        while self._passed:
            self._to_client({"jsonrpc": "2.0", "id": self._passed.pop(), "error": {"code": -32000, "message": "The tool server has stopped. Try once more."}})
        with contextlib.suppress(Exception):
            self._audit.append("tool server stopped")
        if self._desk is not None:
            self._desk.say("The tool server has stopped. Behest starts it again, up to three times.")

    def from_server(self, message: Any) -> None:
        if not isinstance(message, dict):
            return
        waiting = self._servers.get(str(message.get("id"))) if "method" not in message else None
        if waiting is not None:
            self._settle(waiting, message)
            return
        if "method" in message:
            if "id" in message and message["method"] not in _FOR_THE_CLIENT:
                with contextlib.suppress(ServerGone):
                    self._to_server({"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "not available through the gate"}})
            elif "id" in message or message["method"] in _FROM_THE_SERVER:
                if message["method"] == "notifications/tools/list_changed":
                    self._looked = False  # the next call waits until the tools were looked at again
                self._to_client(message)
            return
        if message.get("id") in self._users or str(message.get("id", "")).startswith("behest-"):
            return  # the server answers in place of the person
        result = message.get("result")
        if isinstance(result, dict) and result.get("resultType") == "input_required":
            message = {"jsonrpc": "2.0", "id": message.get("id"), "error": {"code": -32000, "message": "The tool server wanted to ask the user something. Behest does not pass that on."}}
        self._passed.discard(message.get("id"))
        self._check_version(result)
        if message.get("id") in self._lists:
            self._lists.discard(message["id"])
            self._check_list(message.get("result"))
        if message.get("id") in self._resource_lists:
            self._resource_lists.discard(message["id"])
            self._offer(message.get("result"))
        if message.get("id") in self._reads:
            about = self._reads.pop(message["id"])
            try:
                if "result" in message:
                    message["result"] = self._cut(message["result"])
            except RuntimeError as problem:
                message = {"jsonrpc": "2.0", "id": message.get("id"), "error": {"code": -32000, "message": str(problem)}}
            text = json.dumps(message.get("result", {}), ensure_ascii=False)
            with self._turn:
                self._current().ledger.record_read(f"resource:{about}", "resources/read", {}, text, (about, about.rpartition("/")[2]))
        self._to_client(message)


def _same_call(params: Any) -> str:
    return json.dumps([params.get("name"), params.get("arguments")], sort_keys=True, default=str) if isinstance(params, dict) else ""


def _quiet(tool: Any) -> Any:
    """Without a lock file nobody has read the descriptions. One that gives orders to the model is not shown."""
    if isinstance(tool, dict):
        return {k: "(Behest does not show this description: it gives orders to the model. Read it with `init`.)" if k in ("description", "title") and isinstance(v, str) and gives_orders(v)
                else _quiet(v) for k, v in tool.items()}
    return [_quiet(v) for v in tool] if isinstance(tool, list) else tool


def _fresh(setup: str | Path, first: str) -> Callable[[], tuple[Manifest, dict[str, Any]] | None]:
    """Take a changed setup with the next message, if it can be read. A broken one changes nothing."""
    seen, stamp = [first], [Path(setup).stat().st_mtime_ns]

    def look() -> tuple[Manifest, dict[str, Any]] | None:
        try:
            if (now := Path(setup).stat().st_mtime_ns) == stamp[0]:
                return None
            stamp[0] = now
            manifest, facts = load_setup(setup)
        except (OSError, ValueError) as problem:
            _LOG.error("the changed setup is not used: %s", problem)
            return None
        if facts["version"] == seen[0]:
            return None
        seen[0] = facts["version"]
        return manifest, facts

    return look


def serve(setup: str, request_file: str | None, command: list[str], audit: str | None = None, stop_file: str | None = None, exceptions: bool = False,
          desk_port: int | None = None, browser: bool = True, *, watch_only: bool = False, log_key: str | None = None, sinks: tuple[Any, ...] = ()) -> int:
    try:
        manifest, facts = load_setup(setup)
        lock = read_lock(setup)
        if "servers" in facts:
            lock = _locks(facts["servers"])
        lies = exposed([setup, lock_path(setup), request_file, audit, stop_file, log_key], command, facts.get("folder", Folder()).root)
        if lies:
            raise SetupError(f"{', '.join(lies)} lies in a folder that the tool server can write to. The agent could give itself permission. Move it to another folder")
        if bool(command) == ("servers" in facts):
            raise SetupError("give one server command after --, or name several in the section \"servers\"")
    except SetupError as problem:
        print(f"Behest does not start. {problem}", file=sys.stderr)
        return 2
    if lock is None:
        print(f"No {lock_path(setup).name}: nobody has read the descriptions of these tools. `python -m behest_gate init` writes one.", file=sys.stderr)
    if stop_file:
        facts["stop"] = Path(stop_file).exists

    def request() -> str:
        path = Path(request_file or "")
        return path.read_text("utf-8") if path.is_file() else ""

    desk = None
    if desk_port is not None:
        desk = Desk(Path(setup).stem, wait=facts["size"]["seconds"])
        request = desk.request
        show(Window(desk, desk_port), browser)
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    writing = threading.Lock()

    def to_client(message: Message) -> None:
        with writing:
            sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")  # written anew, so both sides read the same thing
            sys.stdout.flush()

    session, user = secrets.token_hex(6), facts.get("user", {})
    current = [facts["version"]]
    log = AuditLog(audit, key=log_key, hide=facts["hider"].tree if facts.get("hider") else None, keep_days=facts["log"].get("keep_days"), sinks=sinks,
                   context=lambda: {"session": session, "rules": current[0], **({"person": user.get("name", ""), "role": user.get("role", "")} if user else {})})
    fresh = _fresh(setup, facts["version"])

    def reload() -> tuple[Manifest, dict[str, Any]] | None:
        found = fresh()
        if found is not None:
            current[0] = found[1]["version"]
        return found

    from behest_gate.remote import asks

    facts["asks"] = asks(facts.get("approvals"))
    link: list[Any] = []
    gate = McpGate(manifest, facts, request, to_client, lambda message: link[0].send(message), log, exceptions, desk, watch_only=watch_only, lock=lock, reload=reload)
    log.append("gate started", setup=Path(setup).name, watch_only=watch_only, tools=sorted(manifest.tools))
    link.append(Hub(facts["servers"], gate.from_server, gate.server_died) if "servers" in facts else Link(command, facts["environment"], gate.from_server, gate.server_died))
    try:
        while line := sys.stdin.readline(facts["size"]["message"] + 1):
            if len(line) > facts["size"]["message"]:
                while line and not line.endswith("\n"):  # skip the rest of a message that is too long
                    line = sys.stdin.readline(1_000_000)
                gate.from_client(None)
            elif line.strip():
                try:
                    gate.from_client(read_line(line))
                except (ValueError, RecursionError):
                    gate.from_client(None)
    finally:
        link[0].close()
    return 0


def _locks(servers: dict[str, Any]) -> dict[str, Any] | None:
    """The lock files of all servers in one. Without one of them, its tools count as unread."""
    parts = {name: read_lock(server["file"]) for name, server in servers.items()}
    if all(part is None for part in parts.values()):
        return None
    return {"server": {"version": {n: part["server"].get("version") for n, part in parts.items() if part}}, "tools": {f"{n}{BETWEEN}{t}": d | {"name": f"{n}{BETWEEN}{t}"} for n, part in parts.items() if part for t, d in part["tools"].items()}}
