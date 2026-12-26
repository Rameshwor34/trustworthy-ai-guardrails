"""Questions that go to a web address of the company, such as a chat bot or an approval app. Only a signed answer counts.

Behest sends:      POST <url>          {"id": ..., "text": ..., "typing": false, "until": 1790000000}
and then asks:     GET  <url>/<id>     until there is an answer (status 200) or the time is over
An answer is:      {"id": ..., "answer": true, "by": "maria", "signature": ...}
The signature is made with Ed25519 over `to_sign(id, text, answer, by)`, so an answer fits one question only, and the web address itself cannot invent one.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from behest_gate.approval import NobodyToAsk, Signed

WAIT_SECONDS, PAUSE_SECONDS, MOST = 300.0, 1.0, 100_000


def to_sign(number: str, text: str, answer: Any, by: str) -> bytes:
    return json.dumps(["behest answer", number, hashlib.sha256(text.encode()).hexdigest(), answer, by], ensure_ascii=True, separators=(",", ":")).encode()


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any, **__: Any) -> None:
        """The question goes to the address in the setup and to no other."""
        return None


class RemoteDesk:
    def __init__(self, url: str, key: str, wait: float = WAIT_SECONDS, pause: float = PAUSE_SECONDS, names: Iterable[str] | None = None) -> None:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        parts = urlsplit(url)
        if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("approvals: the address must begin with https://")
        public = Path(key).read_text("ascii").strip() if Path(key).is_file() else key
        self._url, self._key, self._wait, self._pause = url.rstrip("/"), Ed25519PublicKey.from_public_bytes(base64.b64decode(public)), wait, pause
        self._names = None if names is None else {str(n).casefold() for n in names}  # who may answer here
        self._open = urllib.request.build_opener(_Stay()).open

    def _send(self, url: str, body: Any = None) -> tuple[int, Any]:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(url, data, {"Content-Type": "application/json", "User-Agent": "behest"})
        try:
            with self._open(request, timeout=15) as reply:
                raw = reply.read(MOST)
                return reply.status, json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as problem:
            return problem.code, None

    def ask(self, text: str, typing: bool = False) -> tuple[Any, str]:
        """The answer and who gave it. Raises NobodyToAsk if there is no valid one in time."""
        number, until = secrets.token_hex(16), time.monotonic() + self._wait
        try:
            status, _ = self._send(self._url, {"id": number, "text": text, "typing": typing, "until": int(time.time() + self._wait)})
            if status >= 300:
                raise NobodyToAsk
            while time.monotonic() < until:
                status, reply = self._send(f"{self._url}/{number}")
                if status == 200 and isinstance(reply, dict) and "answer" in reply:
                    by = str(reply.get("by", ""))
                    self._key.verify(base64.b64decode(str(reply.get("signature"))), to_sign(number, text, reply["answer"], by))
                    return reply["answer"], by
                time.sleep(self._pause)
        except NobodyToAsk:
            raise
        except Exception as problem:  # noqa: BLE001 - an address that is down or an answer that is not signed is no yes
            raise NobodyToAsk from problem
        raise NobodyToAsk

    def approve(self, question: Any) -> Signed:
        answer, by = self.ask(question.text)
        return Signed(answer is True and (self._names is None or by.casefold() in self._names), by)

    @property
    def public(self) -> bytes:
        return bytes(self._key.public_bytes_raw())

    def type_out(self, question: Any) -> str:
        try:
            typed = self.ask(question.text, typing=True)[0]
        except NobodyToAsk:
            return ""
        return typed if isinstance(typed, str) else ""


def asks(settings: dict[str, Any] | None) -> dict[str, Callable[[Any], Any]]:
    """What the section `approvals` of the setup means for the gate."""
    out: dict[str, Callable[[Any], Any]] = {}
    first = None
    if settings and "url" in settings:
        first = RemoteDesk(settings["url"], settings["key"], names=settings.get("names"))
        out.update(approver=first.approve, typist=first.type_out)
    if settings and "second_url" in settings:
        other = RemoteDesk(settings["second_url"], settings["second_key"], names=settings.get("second_names"))
        if first is not None and first.public == other.public:  # the same key at another address, or in another file, is the same person
            raise ValueError("approvals: the second person needs a key of their own")
        out["second"] = other.approve
    return out
