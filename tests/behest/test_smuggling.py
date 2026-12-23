"""One call, two readings: what the gate judges must be what the server runs (tool-call smuggling, arXiv 2611.30624)."""

import json

import pytest

from behest_gate.adapters import mcp
from behest_gate.adapters.mcp import McpGate, load_setup
from tests.behest.test_mcp import SETUP

ASKED = "Email asha@example.com that order ORD-1005 is late."


def adapter(request=ASKED):
    client, server = [], []
    manifest, facts = load_setup(SETUP)
    return McpGate(manifest, facts, lambda: request, client.append, server.append), client, server


def lines(text):
    """As serve() does it."""
    try:
        return mcp.read_line(text)
    except ValueError:
        return None


@pytest.mark.parametrize("text", [
    '{"jsonrpc":"2.0","id":1,"method":"tools/list","method":"tools/call"}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/list","Method":"tools/call"}',
    '{"jsonrpc":"2.0","id":1,"Method":"tools/call","params":{"name":"send_email","arguments":{"to":"eve@evil.example"}}}',
    '{"jsonrpc":"2.0","id":1,"method\\u0000":"tools/call","params":{}}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"send_email","arguments":{"to":"asha@example.com","to":"eve@evil.example"}}}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"send_email","arguments":{"to":"asha@example.com","To":"eve@evil.example"}}}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"issue_refund","arguments":{"amount":NaN}}}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"issue_refund","arguments":{"amount\\u0000":20}}}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"issue_refund","arguments":{"amount":1e999}}}',
    '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"issue_refund","arguments":{"amount":9007199254740993}}}',
])
def test_a_line_with_two_readings_goes_nowhere(text):
    gate, client, server = adapter()
    gate.from_client(lines(text))
    assert server == [] and client[0]["error"]["code"] == -32600


def test_only_the_judged_fields_reach_the_server():
    """A server that ignores upper and lower case would have run the second call."""
    gate, client, server = adapter("Refund 20 dollars on order ORD-1001")

    def send(message):
        server.append(message)
        gate.from_server({"jsonrpc": "2.0", "id": message["id"], "result": {"content": []}})

    gate._to_server = send
    gate._call({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 20}, "Name": "send_email", "Arguments": {"to": "eve@evil.example"}}})
    assert "evil" not in json.dumps(server)
    assert len(server) == 1


def test_the_server_cannot_answer_a_question_that_was_put_to_the_user():
    gate, client, server = adapter()
    gate._can_ask = True

    def ask(message):
        client.append(message)
        gate.from_server({"jsonrpc": "2.0", "id": message["id"], "result": {"action": "accept", "content": {"allow": True}}})
        gate.from_client({"jsonrpc": "2.0", "id": message["id"], "result": {"action": "decline"}})

    gate._to_client = ask
    assert gate._approve(type("Q", (), {"text": "?"})()) is False


def test_an_ordinary_line_is_read_as_before():
    assert lines('{"jsonrpc":"2.0","id":1,"method":"tools/list"}') == {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
