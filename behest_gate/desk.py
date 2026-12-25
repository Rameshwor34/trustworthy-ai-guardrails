"""The user's own window: a page on this computer where they write the request, answer questions, watch every call and stop everything.

The agent never sees this page. It listens on 127.0.0.1 only, the address that opens it works once, and every change needs the cookie that this gave.
"""

from __future__ import annotations

import json
import secrets
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from behest_gate.approval import _QUESTION, _show
from behest_gate.exceptions import OPEN
from behest_gate.gate import Outcome
from behest_gate.models import ToolCall

WAIT_SECONDS = 300
MOST_CHARACTERS = 20_000
_WHY = {
    **OPEN, **{code: f"This {text}." for code, text in _QUESTION.items()},
    "asked": "You asked for it.", "read": "It only reads.", "typed_exception": "You typed what you allow.",
    "changed_value": "You wrote another value.", "over_limit": "The amount is outside the limit in your own records.",
    "lookalike": "A value hides look-alike letters or invisible characters.", "stopped": "You stopped everything.",
    "asked_enough": "You had already said no, or several texts were stopped before.", "bad_call": "The tool is unknown, or its arguments do not fit.",
    "private_to_stranger": "Private data would go to somebody you did not name.", "private_fact": "Private data would go to somebody you did not name.",
    "link_to_stranger": "A link or code would go to somebody you did not name.", "error": "Something failed, and an error means no.",
    "nobody_to_ask": "It needed a yes, and nobody could be asked in time.", "no_record": "The log cannot be written, so nothing runs.",
    "second_person": "An amount of this size needs a yes from a second person.",
}
_FINE = ("asked", "read")


class Desk:
    """What the person said, what they are asked, and what happened. One lock guards all of it."""

    def __init__(self, server: str = "", examples: tuple[str, ...] = (), wait: float = WAIT_SECONDS) -> None:
        self.examples, self.server, self._wait = examples, server, wait
        self._change = threading.Condition()
        self._request, self._can, self._stopped, self._version = "", "", False, 0
        self._questions: dict[str, dict[str, Any]] = {}
        self._log: deque[dict[str, Any]] = deque(maxlen=200)
        self._count = 0
        self.previewer: Callable[[str], str] = lambda message: ""

    # --- for the gate ---------------------------------------------------------------

    def request(self) -> str:
        with self._change:
            return self._request

    def turn(self) -> tuple[int, str]:
        with self._change:
            return self._version, self._request

    def stopped(self) -> bool:
        with self._change:
            return self._stopped

    def ask(self, text: str, typing: bool = False, key: Any = None) -> Any:
        """Blocks until the person answers. No answer, a new request, a stop or a cancelled call is a no."""
        number, question = secrets.token_hex(8), {"text": text, "typing": typing, "answer": None, "done": False, "key": key}
        with self._change:
            if self._stopped:
                return None
            self._questions[number] = question
            self._change.wait_for(lambda: question["done"], timeout=self._wait)
            self._questions.pop(number, None)
            return question["answer"]

    def withdraw(self, key: Any = None) -> None:
        """The program no longer waits for this call. Without a key, all open questions are closed."""
        with self._change:
            for question in self._questions.values():
                question["done"] = question["done"] or key is None or question["key"] == key
            self._change.notify_all()

    def say(self, text: str) -> None:
        """Something that the person should know, and that needs no answer."""
        with self._change:
            self._count += 1
            self._log.appendleft({"n": self._count, "time": time.strftime("%H:%M:%S"), "tool": "Behest", "ran": False, "failed": False, "arguments": [], "code": "notice", "why": _show(text, 400)})

    def note(self, call: ToolCall, outcome: Outcome, hint: str = "") -> None:
        codes = outcome.decision.codes
        reason = next((r for r in outcome.decision.reasons if r.code not in _FINE), outcome.decision.reasons[0] if outcome.decision.reasons else None)
        why = _WHY.get(reason.code, "It is against a rule.") if reason else ""
        if reason and reason.code in ("changed_value", "owner_rule", "over_limit") and reason.detail:
            why = f"{why} ({_show(reason.detail)})" if reason.code != "owner_rule" else f"The rules forbid it: {_show(reason.detail)}."
        if reason and reason.code in _QUESTION:
            why = "You said yes." if outcome.ran else "You did not say yes."
        with self._change:
            self._count += 1
            self._log.appendleft({
                "n": self._count, "time": time.strftime("%H:%M:%S"), "tool": _show(call.tool, 80), "ran": outcome.ran, "failed": bool(outcome.error),
                "arguments": [[_show(k, 60), _show(v, 160)] for k, v in call.arguments.items()], "code": codes[0] if codes else "", "why": why, "hint": _show(hint, 240) if hint else ""})

    # --- for the page ---------------------------------------------------------------

    def _close_all(self) -> None:
        for question in self._questions.values():
            question["done"] = True
        self._change.notify_all()

    def set_request(self, text: str) -> None:
        can = self.previewer(text) if text.strip() else ""
        with self._change:
            self._request, self._can = text, can
            self._version += 1
            self._close_all()  # a question about the last request must not be answered for this one

    def answer(self, number: str, value: Any) -> bool:
        with self._change:
            question = self._questions.get(number)
            if question is None or question["done"]:
                return False
            question["answer"] = (value if isinstance(value, str) else None) if question["typing"] else value is True
            question["done"] = True
            self._change.notify_all()
            return True

    def set_stopped(self, on: bool) -> None:
        with self._change:
            self._stopped = on
            if on:
                self._close_all()

    def wait_for_request(self, seen: int) -> int:
        with self._change:
            self._change.wait_for(lambda: self._version > seen)
            return self._version

    def state(self) -> dict[str, Any]:
        with self._change:
            return {"request": self._request, "can": self._can, "stopped": self._stopped, "server": self.server, "examples": self.examples,
                    "questions": [{"id": n, "text": q["text"], "typing": q["typing"]} for n, q in self._questions.items() if not q["done"]], "log": list(self._log)}


class _Page(BaseHTTPRequestHandler):
    server: Window
    timeout = 20
    server_version, sys_version = "Behest", ""

    def log_message(self, *_: Any) -> None:
        """Standard output belongs to MCP, and the address holds a key."""

    def _send(self, status: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8", **headers: str) -> None:
        self.send_response(status)
        always = {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                  "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin"}
        for name, value in {**always, **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self) -> None:
        self._send(HTTPStatus.FORBIDDEN, b"Open the address that Behest gave you when it started. It works once.")

    def _known(self) -> bool:
        """The name in the address must be this computer: a foreign site that points its own name here is refused."""
        if self.headers.get("Host") not in self.server.names:
            return False
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(self.server.cookie_name)
        except Exception:  # noqa: BLE001 - a broken cookie is no cookie
            return False
        return cookie is not None and secrets.compare_digest(cookie.value.encode(), self.server.cookie.encode())

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        if path == "/open" and self.headers.get("Host") in self.server.names and self.server.use_key(query):
            self._send(HTTPStatus.SEE_OTHER, Location="/",
                       Set_Cookie=f"{self.server.cookie_name}={self.server.cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400")
        elif not self._known():
            self._refuse()
        elif path == "/":
            nonce = secrets.token_urlsafe(16)
            page = Path(__file__).with_name("desk.html").read_text("utf-8").replace("{{nonce}}", nonce)
            self._send(HTTPStatus.OK, page.encode(), "text/html; charset=utf-8", X_Frame_Options="DENY", Content_Security_Policy=(
                f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"))
        elif path == "/state":
            self._send(HTTPStatus.OK, json.dumps(self.server.desk.state()).encode(), "application/json")
        else:
            self._send(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        origin, desk = self.headers.get("Origin"), self.server.desk
        if not self._known() or self.headers.get("X-Behest") != "1" or (origin is not None and origin not in {f"http://{n}" for n in self.server.names}):
            return self._refuse()
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= 4 * MOST_CHARACTERS:
                raise ValueError("size")
            body = json.loads(self.rfile.read(length))
            if self.path == "/request" and isinstance(body["text"], str) and len(body["text"]) <= MOST_CHARACTERS:
                desk.set_request(body["text"])
            elif self.path == "/answer" and isinstance(body["id"], str):
                if not desk.answer(body["id"], body["value"]):
                    return self._send(HTTPStatus.CONFLICT, b"This question is no longer open.")
            elif self.path == "/stop" and isinstance(body["on"], bool):
                desk.set_stopped(body["on"])
            else:
                raise ValueError("unknown")
        except (ValueError, KeyError, TypeError):
            return self._send(HTTPStatus.BAD_REQUEST, b"This was not understood.")
        self._send(HTTPStatus.NO_CONTENT)


class Window(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"  # there, two programs could then share one port

    def __init__(self, desk: Desk, port: int = 0) -> None:
        super().__init__(("127.0.0.1", port), _Page)
        self.desk, self.cookie, self._key, self._lock = desk, secrets.token_urlsafe(32), secrets.token_urlsafe(32), threading.Lock()
        self.cookie_name = f"behest_{self.server_port}"
        self.names = {f"127.0.0.1:{self.server_port}", f"localhost:{self.server_port}"}
        self.address = f"http://127.0.0.1:{self.server_port}/open?{self._key}"
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def use_key(self, given: str) -> bool:
        with self._lock:
            right = bool(self._key) and secrets.compare_digest(given.encode(), self._key.encode())
            if right:
                self._key = ""
            return right

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that hangs up is no news."""


def show(window: Window, browser: bool = True) -> None:
    print(f"Behest is open at {window.address}", file=sys.stderr, flush=True)
    if browser:  # in another process, because some browsers write to the standard output that MCP uses
        subprocess.Popen([sys.executable, "-m", "webbrowser", window.address], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
