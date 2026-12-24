"""Answers from another device. The gate knows only the public key, so nothing that runs beside it can say yes. Needs cryptography.

    python -m behest_gate.adapters.signed keygen user.key          prints the public key; keep the file away from the agent
    python -m behest_gate.adapters.signed answer user.key          reads one question from standard input, shows it, prints the signed answer

    answers = SignedAnswers(public_key, exchange)                  # exchange sends a question and returns the answer, by any way you like
    Gate(..., approver=answers.approve, exceptions=answers.type_out)
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
import time
from collections.abc import Callable
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

Message = dict[str, Any]
LIFETIME_SECONDS = 300


def _signed_part(question: Message, answer: str) -> bytes:
    """The whole question is signed, with the text that the person saw."""
    return json.dumps({"question": question, "answer": answer}, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def sign(private: bytes, question: Message, answer: str) -> Message:
    signature = Ed25519PrivateKey.from_private_bytes(private).sign(_signed_part(question, answer))
    return {"answer": answer, "signature": base64.b64encode(signature).decode()}


class SignedAnswers:
    """Each question has its own number, names the exact call, and expires. An answer therefore fits one call, once."""

    def __init__(self, public: str, exchange: Callable[[Message], Message], clock: Callable[[], float] = time.time) -> None:
        self._key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public))
        self._exchange, self._clock = exchange, clock

    def _ask(self, call: Any, text: str) -> str:
        question = {"number": secrets.token_hex(16), "call": call.digest, "text": text, "expires": int(self._clock()) + LIFETIME_SECONDS}
        reply = self._exchange(json.loads(json.dumps(question)))
        try:
            self._key.verify(base64.b64decode(reply["signature"], validate=True), _signed_part(question, reply["answer"]))
        except (InvalidSignature, KeyError, TypeError, ValueError):
            return ""
        return reply["answer"] if self._clock() < question["expires"] else ""

    def approve(self, request: Any) -> bool:
        return self._ask(request.call, request.text) == "yes"

    def type_out(self, request: Any) -> str:
        return self._ask(request.call, request.text)


def main(arguments: list[str]) -> int:
    if len(arguments) != 2 or arguments[0] not in ("keygen", "answer"):
        print(__doc__)
        return 2
    if arguments[0] == "keygen":
        key = Ed25519PrivateKey.generate()
        with os.fdopen(os.open(arguments[1], os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(key.private_bytes_raw())
        print(base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode())
        return 0
    question = json.loads(sys.stdin.readline())
    print(question["text"], file=sys.stderr)
    print("yes, or what the text asks you to type: ", end="", file=sys.stderr, flush=True)
    with open("/dev/tty" if os.name == "posix" else "CONIN$", encoding="utf-8") as person, open(arguments[1], "rb") as file:
        print(json.dumps(sign(file.read(), question, person.readline().strip())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
