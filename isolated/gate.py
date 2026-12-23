"""The gate as a service of its own. The agent can reach one port of it and nothing else.

    agent  -> port 7000: MCP, every call is judged
    user   -> port 7001: the user's message, and the answers to questions. On another network, and only with the user's key
    tools  <- the gate dials them with a key that only the gate and the tools have
"""

from __future__ import annotations

import hmac
import json
import os
import socket
import threading
from concurrent.futures import Future
from typing import Any

from behest_gate.adapters.mcp import McpGate, load_setup, read_line
from behest_gate.approval import ApprovalRequest
from behest_gate.audit import AuditLog
from isolated.wire import Wire, dial, secret

PASS_ON = {"initialize", "notifications/initialized", "ping", "tools/list", "tools/call"}
WAIT_SECONDS = 60


class User:
    """The only one who can say what is wanted, and the only one who can say yes."""

    def __init__(self) -> None:
        self.message, self._wire, self._open, self._count = "", None, {}, 0

    def take(self, message: str) -> None:
        """What the user says now ends every question about what they said before."""
        self.message = message
        for answer in list(self._open.values()):
            if not answer.done():
                answer.set_result(False)

    def ask(self, text: str) -> bool:
        wire = self._wire
        if wire is None:
            return False
        self._count += 1
        number, answer = self._count, Future()
        self._open[number] = answer
        try:
            wire.send({"question": text, "id": number})
            return answer.result(timeout=WAIT_SECONDS) is True
        except Exception:  # noqa: BLE001 - nobody answered: no
            return False
        finally:
            self._open.pop(number, None)

    def serve(self, wire: Wire, key: str, new_message: Any) -> None:
        known = False
        for line in wire.lines():
            try:
                said = json.loads(line)
                if not known:
                    if not hmac.compare_digest(str(said.get("key", "")).encode(), key.encode()):
                        break
                    known, self._wire = True, wire
                elif isinstance(said.get("message"), str):
                    self.take(said["message"])
                    new_message()
                    wire.send({"ready": True})
                elif said.get("id") in self._open and not self._open[said["id"]].done():
                    self._open[said["id"]].set_result(said.get("allow"))
            except (ValueError, AttributeError, TypeError):
                break
        if self._wire is wire:
            self._wire = None
        wire.close()


class IsolatedGate(McpGate):
    """Questions go to the user's own network. An answer from the agent's side counts for nothing."""

    def __init__(self, setup: str, user: User, to_tools: Any, audit: AuditLog | None = None) -> None:
        manifest, facts = load_setup(setup)
        self._user, self._agent = user, None
        super().__init__(manifest, facts, lambda: user.message, self._reply, to_tools, audit)

    def _reply(self, message: dict[str, Any]) -> None:
        if self._agent is not None:
            try:
                self._agent.send(message)
            except OSError:
                pass  # it hung up

    def _approve(self, question: ApprovalRequest) -> bool:
        return self._user.ask(question.text)

    def new_message(self) -> None:
        with self._turn:
            self._seen = ""  # the same words sent twice are two requests

    def serve(self, wire: Wire) -> None:
        """One agent at a time. What was used up stays used up when it dials again."""
        self._agent = wire
        for line in wire.lines():
            try:
                message = read_line(line)
            except (ValueError, RecursionError):
                message = None
            if isinstance(message, dict) and message.get("method") not in PASS_ON:
                self._reply({"jsonrpc": "2.0", "id": message.get("id"), "error": {"code": -32601, "message": "not available"}})
                continue
            try:
                self.from_client(message)
            except Exception:  # noqa: BLE001 - a broken message must not stop the gate
                break
        wire.close()


def listen(address: str, port: int, handle: Any, at_once: bool) -> None:
    server = socket.create_server((address, port))
    while True:
        link, _ = server.accept()
        if at_once:
            threading.Thread(target=handle, args=(Wire(link),), daemon=True).start()
        else:
            handle(Wire(link))


def main() -> None:
    tools = Wire(dial(os.environ["TOOLS_HOST"], 7100))
    tools.send({"key": secret("tools_key")})
    user = User()
    gate = IsolatedGate(os.environ.get("SETUP", "examples/mcp/shop.yaml"), user, tools.send, AuditLog(os.environ.get("AUDIT")))

    def pump() -> None:
        for line in tools.lines():
            try:
                gate.from_server(json.loads(line))
            except ValueError:
                continue
        os._exit(1)  # without tools there is nothing to guard; Docker starts it again

    threading.Thread(target=pump, daemon=True).start()
    key = secret("user_key")
    threading.Thread(target=listen, args=(os.environ["USER_ADDRESS"], 7001, lambda w: user.serve(w, key, gate.new_message), True), daemon=True).start()
    print("gate ready", flush=True)
    listen(os.environ["AGENT_ADDRESS"], 7000, gate.serve, False)


if __name__ == "__main__":
    main()
