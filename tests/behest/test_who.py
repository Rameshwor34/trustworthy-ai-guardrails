"""Who said yes, who may still work, and a service that can be looked after."""

import base64
import json
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from behest_gate import Gate, OwnerRules, RuleCompiler, ToolCall  # noqa: E402
from behest_gate.approval import Signed  # noqa: E402
from behest_gate.audit import AuditLog, read  # noqa: E402
from behest_gate.gate import refusal  # noqa: E402
from behest_gate.identity import Access, NotKnown, Person, new_key, revoke  # noqa: E402
from behest_gate.remote import RemoteDesk, asks  # noqa: E402
from behest_gate.report import why  # noqa: E402
from examples.shopassist.shop import MANIFEST, ShopExecutor  # noqa: E402
from tests.behest.test_service import ASKED, ROOT, SERVER, SHOP, ask, send, start  # noqa: E402, F401

REFUND = ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 60})


def pay(second, first=lambda _: Signed(True, "maria"), person="maria", audit=None):
    rules = OwnerRules(two_people_above={"issue_refund.amount": 50}, roles={"clerk": {}}).for_person(person, "clerk")
    gate = Gate(RuleCompiler().compile("Refund the money for order ORD-1001 as in ticket T-9.", MANIFEST), MANIFEST, owner=rules, approver=first, second=second, audit=audit, **ShopExecutor().guards())
    gate.run(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-9"}), lambda **_: "60 dollars")
    return gate.run(REFUND, lambda **_: "paid")


@pytest.mark.parametrize(("second", "ran"), [("omar", True), ("maria", False), ("MARIA", False), ("", False), ("boss", False)])
def test_the_second_person_is_somebody_else(second, ran):
    outcome = pay(lambda _: Signed(True, second), first=lambda _: Signed(True, "boss"))
    assert outcome.ran is ran and (ran or outcome.message == refusal("second_person"))


def test_the_log_names_both(tmp_path):
    assert pay(lambda _: Signed(True, "omar"), audit=AuditLog(tmp_path / "log")).ran
    entries = list(read(tmp_path / "log"))
    assert [a["by"] for a in entries[-1]["answers"]] == ["maria", "omar"]
    text = why(tmp_path / "log", len(entries) - 1)
    assert "The user (maria) said yes" in text and "The second person (omar) said yes" in text


def test_the_same_key_at_another_address_is_the_same_person(tmp_path):
    key = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()).decode()
    (tmp_path / "second.pub").write_text(key + "\n")
    for again in (key, str(tmp_path / "second.pub")):
        with pytest.raises(ValueError, match="key of their own"):
            asks({"url": "https://a.example/x", "key": key, "second_url": "https://b.example/y", "second_key": again})


def test_only_the_named_people_may_answer(monkeypatch):
    key = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()).decode()
    desk = RemoteDesk("https://a.example/x", key, names=["Omar"])
    question = type("Q", (), {"text": "?"})
    for by, good in (("omar", True), ("eve", False)):
        monkeypatch.setattr(desk, "ask", lambda *_, by=by: (True, by))
        assert desk.approve(question) == Signed(good, by)


# people come and go


def access(tmp_path, text=""):
    key, hashed = new_key()
    file = tmp_path / "access.yaml"
    file.write_text(f"# the team\npeople:\n  maria: {{key_sha256: {hashed}, role: manager}}  # since 2024\n{text}", "utf-8")
    return key, file


def test_a_person_who_is_revoked_is_out_at_once(tmp_path):
    key, file = access(tmp_path)
    doors = Access(file)
    maria = doors.person(key)
    assert doors.still(maria)
    revoke(file, "Maria")
    revoke(file, "tim")
    assert "# since 2024" in file.read_text("utf-8") and file.read_text("utf-8").count("revoked:") == 1
    assert not doors.still(maria)
    with pytest.raises(NotKnown):
        doors.person(key)


def test_a_damaged_access_file_lets_nobody_in(tmp_path):
    key, file = access(tmp_path)
    doors = Access(file)
    maria = doors.person(key)
    file.write_text("people: [", "utf-8")
    assert not doors.still(maria)
    with pytest.raises(NotKnown):
        doors.person(key)


def test_a_login_ends_and_two_people_cannot_share_a_name_in_the_file(tmp_path):
    key, file = access(tmp_path)
    assert not Access(file).still(Person("omar", None, "login:x:1", until=time.time() - 1))
    _, hashed = new_key()
    file.write_text(file.read_text("utf-8") + f"  Maria: {{key_sha256: {hashed}}}\n", "utf-8")
    with pytest.raises(ValueError, match="same name"):
        Access(file)


def test_two_logins_with_one_name_have_two_places(start):  # noqa: F811
    web, keys = start()
    service = web.service
    mine = service.of_person(keys["maria"])
    service.access.person = lambda _: Person("maria", "manager", "login:https://login.example.com:42")
    other = service.of_person("token")
    assert other is not mine and other.agent_key != mine.agent_key


def test_taking_rights_away_ends_a_running_task(start, tmp_path):  # noqa: F811
    web, keys = start(SERVER)
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]
    assert ask(web, agent, "read_ticket", ticket_id="T-501")["state"] == "run"
    assert send(web, agent, "POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})[0] == 200
    process = web.service.of_person(keys["maria"])._link._process
    revoke(tmp_path / "access.yaml", "maria")
    assert send(web, agent, "POST", "/v1/decide", {"tool": "read_ticket", "arguments": {"ticket_id": "T-501"}})[0] == 401
    assert send(web, keys["maria"], "GET", "/v1/desk")[0] == 401
    assert process.wait(timeout=10) is not None, "the tool server is gone too"


def test_each_message_has_its_own_key_and_the_old_one_can_only_report(start):  # noqa: F811
    web, keys = start()
    old = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]
    call = ask(web, old, "issue_refund", order_id="ORD-1001", amount=20)
    new = send(web, keys["maria"], "POST", "/v1/message", {"text": "What is new?"})[1]["agent_key"]
    assert new != old and send(web, old, "POST", "/v1/decide", {"tool": "read_ticket", "arguments": {}})[0] == 401
    assert send(web, old, "POST", "/v1/ran", {"id": call["id"], "result": "paid"})[0] == 200
    web.service.of_person(keys["maria"]).agent_until = 0
    assert send(web, new, "POST", "/v1/decide", {"tool": "read_ticket", "arguments": {}})[0] == 401, "a key has an end"


def test_a_new_role_leaves_no_server_behind(start, tmp_path):  # noqa: F811
    web, keys = start(SERVER)
    file, processes = tmp_path / "access.yaml", []
    for role in ("trainee", "manager", "trainee"):
        text = file.read_text("utf-8")
        maria = next(line for line in text.splitlines() if "maria" in line)
        file.write_text(text.replace(maria, maria.split("role:")[0] + f"role: {role}}}"), "utf-8")
        agent = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]
        send(web, agent, "POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        processes.append(web.service.of_person(keys["maria"])._link._process)
    assert [p.wait(timeout=10) is not None for p in processes[:-1]] == [True, True] and processes[-1].poll() is None


# looking after it


def test_health_and_counts_name_nobody(start, tmp_path):  # noqa: F811
    web, keys = start()

    def get(path):
        with urllib.request.urlopen(f"http://127.0.0.1:{web.server_port}{path}", timeout=10) as reply:
            return reply.status, reply.read().decode()

    assert get("/healthz") == (200, '{"state": "ok"}') and get("/readyz")[0] == 200
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]
    ask(web, agent, "issue_refund", order_id="ORD-1001", amount=79.99)
    text = get("/metrics")[1]
    assert 'behest_calls_total{result="stopped"} 1' in text and "behest_people 1" in text and "maria" not in text and "refund" not in text
    (tmp_path / "access.yaml").write_text("people: [", "utf-8")
    assert send(web, None, "GET", "/readyz")[0] == 503 and get("/healthz")[0] == 200


def test_reading_goes_on_while_a_person_thinks():
    asked, answer = threading.Event(), threading.Event()

    def think(_):
        asked.set()
        return answer.wait(10)

    rules = OwnerRules(most={"issue_refund.amount": 500}, per_hour={"read_ticket": 3})
    gate = Gate(RuleCompiler().compile("Refund order ORD-1001 as in ticket T-9.", MANIFEST), MANIFEST, owner=rules, approver=think, **ShopExecutor().guards())

    def look():
        return gate.run(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-9"}), lambda **_: "60 dollars")

    look()
    worker = threading.Thread(target=gate.run, args=(REFUND, lambda **_: "paid"))
    worker.start()
    assert asked.wait(5)
    started = time.monotonic()
    assert look().ran and look().ran and time.monotonic() - started < 1
    answer.set()
    worker.join()
    assert not look().ran, "the owner's limit for an hour still holds"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such signal")
@pytest.mark.parametrize("ending", ["end", "signal"])
def test_the_last_lines_reach_the_collector(tmp_path, ending):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    got = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Collector)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (tmp_path / "message.txt").write_text(ASKED, "utf-8")
    process = subprocess.Popen([sys.executable, "-m", "behest_gate", "mcp", str(SHOP), "--request-file", str(tmp_path / "message.txt"), "--audit", str(tmp_path / "log"),
                                "--otlp", f"http://127.0.0.1:{server.server_port}/v1/logs", "--", *SERVER], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ))
    process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 20}}}) + "\n")
    process.stdin.flush()
    process.stdout.readline()
    if ending == "signal":
        process.send_signal(signal.SIGTERM)
    else:
        process.stdin.close()
    process.wait(timeout=20)
    server.shutdown()
    written = [e for e in read(tmp_path / "log") if "time" in e]
    assert sum(json.loads(g)["resourceLogs"][0]["scopeLogs"][0]["logRecords"].__len__() for g in got) == len(written) > 2
