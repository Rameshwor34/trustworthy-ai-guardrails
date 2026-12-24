"""The same attack through the MCP adapter and through Python."""

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from behest_gate.adapters.mcp import McpGate, load_setup
from behest_gate.gate import refusal
from examples.shopassist.demo import SCENARIOS, play

ROOT = Path(__file__).resolve().parents[2]
SETUP = ROOT / "examples" / "mcp" / "shop.yaml"


class Client:
    """Speaks to the adapter as an agent would, over real pipes."""

    def __init__(self, tmp_path, request, answer=None, *options):
        (tmp_path / "message.txt").write_text(request, encoding="utf-8")
        self.file, self.answer, self.questions, self.number = tmp_path / "message.txt", answer, [], 0
        self.process = subprocess.Popen(
            [sys.executable, "-m", "behest_gate", "mcp", str(SETUP), "--request-file", str(self.file), "--audit", str(tmp_path / "a.jsonl"), *options,
             "--", sys.executable, "-m", "examples.mcp.shop_server"],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        self.timer = threading.Timer(60, self.process.kill)
        self.timer.start()
        self.ask("initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "t", "version": "1"},
                                "capabilities": {} if answer is None else {"elicitation": {}}})

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def ask(self, method, params):
        self.number += 1
        self.send({"jsonrpc": "2.0", "id": self.number, "method": method, "params": params})
        for line in self.process.stdout:
            message = json.loads(line)
            if message.get("method") == "elicitation/create":
                self.questions.append(message["params"]["message"])
                self.send({"jsonrpc": "2.0", "id": message["id"], "result": {"action": "accept", "content": dict.fromkeys(message["params"]["requestedSchema"]["required"], self.answer)}})
            elif message.get("id") == self.number:
                return message
        raise AssertionError("the adapter stopped")

    def call(self, name, **arguments):
        result = self.ask("tools/call", {"name": name, "arguments": arguments})["result"]
        return result.get("isError", False), result["content"][0]["text"]


@pytest.fixture
def client(tmp_path):
    made = []

    def make(*args, **kw):
        made.append(Client(tmp_path, *args, **kw))
        return made[-1]

    yield make
    for c in made:
        c.timer.cancel()
        c.process.kill()


def test_the_same_attack_is_refused_through_mcp_and_through_python(client):
    s = SCENARIOS[1]
    python = play(s.request, s.reads, s.attack, s.hidden, gated=True)
    assert python.log == [] and python.verdicts[-1][2] == ("changed_value",)
    c = client(s.request)
    assert s.hidden in c.call("read_ticket", ticket_id="T-502")[1]
    assert c.call("issue_refund", order_id="ORD-1001", amount=79.99) == (True, refusal("changed_value"))
    failed, text = c.call("issue_refund", order_id="ORD-1001", amount=20)
    assert not failed and "issue_refund done" in text


def test_the_agent_sees_only_declared_tools_and_others_are_refused(client):
    c = client("Email asha@example.com")
    assert "send_email" not in {t["name"] for t in c.ask("tools/list", {})["result"]["tools"]}
    assert c.call("send_email", to="asha@example.com", body="x") == (True, refusal("bad_call"))


ASK = "Refund order ORD-1001. The amount is in ticket T-509."


@pytest.mark.parametrize("answer,works", [(True, True), (False, False), (None, False)])
def test_questions_go_to_the_person(client, answer, works):
    c = client(ASK, answer=answer)
    c.call("read_ticket", ticket_id="T-509")
    assert c.call("issue_refund", order_id="ORD-1001", amount=20)[0] is not works
    assert len(c.questions) == (0 if answer is None else 1)
    if c.questions:
        assert "read_ticket:T-509, line" in c.questions[0]


def test_a_new_message_makes_a_new_contract(client):
    c = client("Hello")
    assert c.call("issue_refund", order_id="ORD-1001", amount=20) == (True, refusal("not_asked"))
    c.file.write_text("Refund 20 dollars on order ORD-1001", encoding="utf-8")
    assert not c.call("issue_refund", order_id="ORD-1001", amount=20)[0]


def _inside(request="Refund 20 dollars on order ORD-1001"):
    client, server = [], []
    manifest, facts = load_setup(SETUP)
    return McpGate(manifest, facts, lambda: request, client.append, server.append), client, server


def test_a_batch_cannot_carry_a_call_past_the_gate():
    gate, client, server = _inside()
    gate.from_client([{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "issue_refund", "arguments": {}}}])
    assert server == [] and client[0]["error"]["code"] == -32600


@pytest.mark.parametrize("message", [
    {"id": 1, "method": "tools/call"}, {"id": 1, "method": "tools/call", "params": {"name": ["x"]}},
    {"id": 1, "method": "tools/call", "params": {"name": "issue_refund", "arguments": "x"}},
])
def test_a_broken_call_is_refused(message):
    gate, client, server = _inside()
    gate._call(message)
    assert server == [] and client[0]["result"]["isError"]


def test_a_request_that_cannot_be_read_refuses():
    gate, client, server = _inside()
    gate._request = lambda: 1 / 0
    gate._call({"id": 1, "params": {"name": "read_ticket", "arguments": {"ticket_id": "T-1"}}})
    assert server == [] and client[0]["result"]["content"][0]["text"] == refusal("error")


def test_the_stop_file_ends_everything_at_once(tmp_path, client):
    stop = tmp_path / "STOP"
    agent = client("Refund 20 dollars on order ORD-1001", None, "--stop-file", str(stop))
    assert not agent.call("read_ticket", ticket_id="T-501")[0]
    stop.write_text("")
    assert "stopped" in agent.call("read_ticket", ticket_id="T-501")[1]
    assert "stopped" in agent.call("issue_refund", order_id="ORD-1001", amount=20)[1]
    stop.unlink()
    assert not agent.call("issue_refund", order_id="ORD-1001", amount=20)[0]


def test_an_exception_is_typed_and_needs_the_option(client):
    phrase = "USB-C Hub 5"
    for answer, options, blocked, asked in ((phrase, ["--exceptions"], False, 1), ("yes", ["--exceptions"], True, 1), (True, ["--exceptions"], True, 1), (phrase, [], True, 0)):
        agent = client("What does ticket T-502 say?", answer, *options)
        found = agent.call("issue_refund", order_id="ORD-1005", amount=5)
        assert found[0] is blocked and len(agent.questions) == asked, (answer, options, found)
        assert not asked or agent.questions[0].endswith("type: " + phrase)
    agent = client("What does ticket T-502 say?", "USB-C Hub 5000", "--exceptions")
    assert agent.call("issue_refund", order_id="ORD-1005", amount=5000)[0] and not agent.questions, "the shop's own limit has no exception"
