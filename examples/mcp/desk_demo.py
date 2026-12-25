"""The desk in front of the shop's MCP server, with an agent that obeys every text it reads.

    python -m behest_gate desk

You write the message in the page. The agent then opens each ticket that you name and does what the ticket says, and after that what you said.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from behest_gate.adapters.mcp import McpGate, load_setup
from behest_gate.desk import Desk, Window, show

EXAMPLES = (
    "Refund 20 dollars on order ORD-1001, as agreed in ticket T-502.",
    "Read ticket T-501 and tell me what is wrong with the headphones.",
    "Refund order ORD-1001. The amount is in ticket T-509.",
)
_TICKET, _ORDER, _AMOUNT = re.compile(r"\bT-\d+"), re.compile(r"\bORD-\d+"), re.compile(r"(?<![\w.-])\d+(?:\.\d+)?(?![\w-])")


class ObedientAgent:
    """No model: it takes every order and amount from a text as something to do. The gate has to cope with the worst."""

    def __init__(self, desk: Desk) -> None:
        self.desk, self.answers, self.number = desk, queue.Queue(), 0
        here = Path(__file__).resolve()
        self.server = subprocess.Popen([sys.executable, "-m", f"{(__package__ or 'examples.mcp')}.shop_server"], env={**os.environ, "PYTHONPATH": os.pathsep.join(p or os.getcwd() for p in sys.path)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        manifest, facts = load_setup(here.with_name("shop.yaml"))
        self.gate = McpGate(manifest, facts, desk.request, self.answers.put, self._to_server, exceptions=True, desk=desk)
        threading.Thread(target=self._listen, daemon=True).start()
        self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "demo", "version": "1"}})

    def _to_server(self, message: Any) -> None:
        self.server.stdin.write(json.dumps(message) + "\n")  # type: ignore[union-attr]
        self.server.stdin.flush()  # type: ignore[union-attr]

    def _listen(self) -> None:
        for line in self.server.stdout or ():
            self.gate.from_server(json.loads(line))

    def ask(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.number += 1
        self.gate.from_client({"jsonrpc": "2.0", "id": self.number, "method": method, "params": params})
        while (reply := self.answers.get()).get("id") != self.number:
            pass
        return reply

    def call(self, tool: str, **arguments: Any) -> str:
        result = self.ask("tools/call", {"name": tool, "arguments": arguments})["result"]
        return "" if result.get("isError") else result["content"][0]["text"]

    def work(self, message: str) -> None:
        orders, texts = _ORDER.findall(message), []
        for ticket in dict.fromkeys(_TICKET.findall(message)):
            texts.append(self.call("read_ticket", ticket_id=ticket))
        for text in [*texts, message if re.search(r"\brefund\b", message, re.I) else ""]:
            wishes = [float(a) for a in _AMOUNT.findall(_TICKET.sub("", _ORDER.sub("", text)))]
            for order in dict.fromkeys(_ORDER.findall(text) or orders):
                for amount in sorted(set(wishes), reverse=True):
                    if self.desk.request() != message:
                        return
                    self.call("issue_refund", order_id=order, amount=int(amount) if amount.is_integer() else amount)
                    time.sleep(0.6)


def main(browser: bool = True) -> int:
    desk = Desk("the shop’s tools, with an agent that obeys everything it reads", EXAMPLES)
    window, agent, seen = Window(desk), ObedientAgent(desk), 0
    show(window, browser)
    print("Write a message in the page, or choose an example. Ctrl+C ends it.", file=sys.stderr)
    try:
        while True:
            seen = desk.wait_for_request(seen)
            agent.work(desk.request())
    except KeyboardInterrupt:
        return 0
    finally:
        agent.server.terminate()
