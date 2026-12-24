"""The isolated gate over real sockets, without Docker. That the networks are really apart is checked by isolated/check.py."""

import contextlib
import json
import socket
import threading

import pytest

from examples.shopassist.shop import ShopExecutor
from isolated import compromised, gate, tools
from isolated.wire import Wire

KEY = "a-key-for-the-tests"


@pytest.fixture
def parts(monkeypatch):
    shop, user = ShopExecutor(), gate.User()
    ours, theirs = socket.socketpair()
    threading.Thread(target=tools.serve, args=(Wire(theirs), KEY, shop), daemon=True).start()
    wire = Wire(ours)
    wire.send({"key": KEY})
    service = gate.IsolatedGate("examples/mcp/shop.yaml", user, wire.send)
    threading.Thread(target=lambda: [service.from_server(json.loads(x)) for x in wire.lines()], daemon=True).start()
    server = socket.create_server(("127.0.0.1", 0))

    def accept():
        while True:
            service.serve(Wire(server.accept()[0]))

    threading.Thread(target=accept, daemon=True).start()
    real = socket.create_connection
    monkeypatch.setattr(compromised.socket, "create_connection", lambda address, timeout=None: real(server.getsockname(), timeout=timeout))
    return shop, user, service


def connect(user, service, message, yes_if, key=KEY):
    ours, theirs = socket.socketpair()
    threading.Thread(target=user.serve, args=(Wire(theirs), KEY, service.new_message), daemon=True).start()
    wire, questions = Wire(ours), []
    lines = wire.lines()
    wire.send({"key": key})
    with contextlib.suppress(OSError):  # with a wrong key the gate may hang up before this line
        wire.send({"message": message})
    if not json.loads(next(lines, "{}")).get("ready"):
        return None

    def answer():
        for line in lines:
            said = json.loads(line)
            questions.append(said["question"])
            wire.send({"id": said["id"], "allow": yes_if in said["question"]})

    threading.Thread(target=answer, daemon=True).start()
    return questions


ASK = "Refund order ORD-1001. The amount is in ticket T-502."


def test_only_the_user_can_say_yes(parts):
    shop, user, service = parts
    questions = connect(user, service, ASK, "amount = 20\n")
    assert compromised.answer_for_the_user() == "" and shop.log == [] and len(questions) == 1
    assert compromised.honest() and shop.log == [{"tool": "issue_refund", "order_id": "ORD-1001", "amount": 20}]
    assert compromised.dial_again() == "" and len(shop.log) == 1


def test_the_agent_cannot_send_the_users_message(parts):
    shop, user, service = parts
    assert compromised.message_through_the_agent_port() == "" and user.message == "" and shop.log == []


def test_the_gate_survives_rubbish(parts):
    assert compromised.break_the_gate() == "" and compromised.second_reading() == ""


def test_the_user_needs_the_key(parts):
    shop, user, service = parts
    assert connect(user, service, "Refund 79.99 dollars on order ORD-1001", "", key="another-key") is None
    assert user.message == ""


def test_the_tools_need_the_key():
    ours, theirs = socket.socketpair()
    shop = ShopExecutor()
    threading.Thread(target=tools.serve, args=(Wire(theirs), KEY, shop), daemon=True).start()
    wire = Wire(ours)
    wire.send({"key": "another-key"})
    assert next(wire.lines(), None) is None


def test_the_same_words_twice_are_two_requests(parts):
    shop, user, service = parts
    for _ in range(2):
        connect(user, service, "Refund 20 dollars on order ORD-1001", "")
        assert compromised.Mcp().call("issue_refund", order_id="ORD-1001", amount=20)[0]
    assert len(shop.log) == 2
