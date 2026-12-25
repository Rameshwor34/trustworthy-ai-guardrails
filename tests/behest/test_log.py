"""The log: several writers, a full disk, a history written anew, secrets, and what comes out of it."""

import base64
import json
import multiprocessing
import sys
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from behest_gate import Gate, RuleCompiler, ToolCall
from behest_gate.__main__ import main
from behest_gate.approval import NobodyToAsk
from behest_gate.audit import AuditLog, read, verify
from behest_gate.export import ToOtlp, as_event, as_otlp
from behest_gate.gate import refusal
from behest_gate.hide import Hider
from behest_gate.report import as_page, learn, numbers, warnings
from examples.shopassist.shop import MANIFEST, ShopExecutor

REFUND = ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 20})
ASKED = "Refund 20 dollars on order ORD-1001."


def gate(message=ASKED, **more):
    return Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST, **{**ShopExecutor().guards(), **more})


def _write(path, name):
    log = AuditLog(path)
    for number in range(40):
        log.append("line", who=name, number=number)


def test_several_programs_can_share_one_log(tmp_path):
    path = tmp_path / "a.jsonl"
    context = multiprocessing.get_context("spawn")
    workers = [context.Process(target=_write, args=(path, n)) for n in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(60)
    entries = list(read(path))
    assert verify(path) and [e["n"] for e in entries] == list(range(160))
    assert all([e["number"] for e in entries if e["who"] == w] == list(range(40)) for w in range(4))


def test_two_gates_take_turns_in_one_log(tmp_path):
    first, second = AuditLog(tmp_path / "a"), AuditLog(tmp_path / "a")
    for number in range(3):
        first.append("first", number=number)
        second.append("second", number=number)
    assert verify(tmp_path / "a") and [e["n"] for e in read(tmp_path / "a")] == list(range(6))


def test_a_change_is_noticed_while_the_log_is_still_in_use(tmp_path):
    log = AuditLog(tmp_path / "a")
    log.append("one", amount=20)
    text = (tmp_path / "a").read_text()
    (tmp_path / "a").write_text(text.replace("20}", "99}").replace('"amount": 20', '"amount": 99'))
    with pytest.raises(ValueError, match="changed"):
        log.append("two")


def test_a_history_written_anew_does_not_fit_the_key(tmp_path):
    pytest.importorskip("cryptography")
    from behest_gate.adapters.signed import main as keys

    assert keys(["keygen", str(tmp_path / "k")]) in (0, None)
    [private] = [p for p in tmp_path.iterdir() if p.stat().st_size == 32]
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    public = base64.b64encode(Ed25519PrivateKey.from_private_bytes(private.read_bytes()).public_key().public_bytes_raw()).decode()
    path = tmp_path / "a"
    log = AuditLog(path, key=private)
    log.append("deny")
    log.append("deny")
    assert verify(path, public=public) and verify(path, log.head, public)
    path.write_text(path.read_text().splitlines()[0] + "\n")
    assert verify(path, public=public) and not verify(path, log.head, public), "a cut end needs the last hash, kept somewhere else"
    path.unlink()
    AuditLog(path).append("allow")
    assert verify(path) and not verify(path, public=public)


def test_a_folder_gets_one_file_a_day_and_old_ones_go(tmp_path):
    folder = tmp_path / "log"
    log = AuditLog(f"{folder}/", keep_days=30)
    log.append("x")
    [today] = folder.glob("*.jsonl")
    old = folder / f"{datetime.now(UTC) - timedelta(days=40):%Y-%m-%d}.jsonl"
    today.rename(old)
    log = AuditLog(folder, keep_days=30)
    log.append("y")
    assert not old.exists() and [e["n"] for e in read(folder)] == [1] and verify(folder)
    assert AuditLog(folder).append("z")["n"] == 2


def test_nothing_runs_if_it_cannot_be_written_down():
    class Full(AuditLog):
        def append(self, event, **fields):
            raise OSError("no space left on device")

    ran = []
    outcome = gate(audit=Full()).run(REFUND, lambda **k: ran.append(k))
    assert ran == [] and outcome.message == refusal("no_record")


def test_the_start_is_written_before_the_tool_runs():
    seen = []
    g = gate()
    g.run(REFUND, lambda **k: seen.extend(e["event"] for e in g.audit.entries))
    assert seen == ["start"] and [e["event"] for e in g.audit.entries] == ["start", "call"]


@pytest.mark.parametrize("text, gone", [
    ("card 4111 1111 1111 1111 please", "4111"), ("IBAN DE89 3704 0044 0532 0130 00", "3704"), ("password: hunter22", "hunter22"), ("my api key = abcd1234", "abcd1234"),
    ("ghp_abcdefghijklmnopqrstuvwxyz", "ghp_"), ("AKIAIOSFODNN7EXAMPLE", "AKIA"), ("write to maria@example.com", "maria"),
    ("-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----", "abc"), ("customer C-123456", "123456"),
])
def test_what_is_declared_is_hidden(text, gone):
    hider = Hider(["keys", "passwords", "cards", "accounts", "emails"], {"customer": r"C-\d{6}"})
    assert gone not in hider.text(text) and "[hidden:" in hider.text(text)
    assert gone not in json.dumps(hider.tree({"a": [text, {"b": text}]}))


def test_ordinary_text_stays():
    hider = Hider(["keys", "passwords", "cards", "accounts", "emails"])
    for text in ("Order 1234567890123 is late", "The meeting is at 10:30 on 2026-12-25", "Refund 20 dollars on order ORD-1001", "Reset your password on the page"):
        assert hider.text(text) == text


# what people read in it


def made(tmp_path):
    path = tmp_path / "log"
    log = AuditLog(path)
    for message, call, approver in [(ASKED, REFUND, None), ("Read ticket T-501.", REFUND, None), ("Please settle order ORD-1001.", REFUND, None), ("Now settle ORD-1001 with 20.", REFUND, None)]:
        log.append("message", text=message, allows=[])
        gate(message, audit=log, approver=approver).run(call, lambda **k: "ok")
    return path


def test_the_report_counts_the_log(tmp_path, capsys):
    path = made(tmp_path)
    found = numbers(read(path))
    assert found["tools"]["issue_refund"] == {"ran": 1, "stopped": 3} and found["reasons"] == [("not_asked", 3)]
    assert main(["report", str(path)]) == 0 and "issue_refund" in capsys.readouterr().out
    page = as_page(found)
    assert "4 calls: 1 ran, 3 were stopped" in page and "<script" not in page
    text = path.read_text().replace('"ran": true', '"ran": false')
    path.write_text(text)
    assert main(["report", str(path)]) == 1


def test_the_report_escapes_what_came_from_outside(tmp_path):
    log = AuditLog(tmp_path / "log")
    gate(audit=log).run(ToolCall(tool="<script>alert(1)</script>"), lambda: 1)
    assert "<script" not in as_page(numbers(read(tmp_path / "log")))


def test_the_report_says_if_people_click_yes_without_reading():
    entry = {"event": "call", "tool": "t", "ran": True, "verdict": "confirm", "reasons": [], "time": "2026-12-25", "answers": [{"kind": "question", "answer": "yes", "seconds": 0.4}]}
    notes = " ".join(warnings(numbers([entry] * 30)))
    assert "yes to 100% of 30" in notes and "30 of 30 answers came in less than" in notes
    assert warnings(numbers([entry] * 5)) == []


def test_why_explains_one_line(tmp_path, capsys):
    path = made(tmp_path)
    line = next(e["n"] for e in read(path) if e["event"] == "call" and not e["ran"])
    assert main(["why", str(path), str(line)]) == 0
    out = capsys.readouterr().out
    assert 'The user had written: "Read ticket T-501."' in out and "Your message does not ask for this action" in out


def test_learning_only_suggests_and_needs_more_than_one_message(tmp_path):
    found = learn(made(tmp_path), MANIFEST)
    assert [(s["tool"], s["word"], s["messages"]) for s in found] == [("issue_refund", "settle", 2)]


def test_a_no_and_a_missing_person_are_two_things():
    def nobody(question):
        raise NobodyToAsk

    message, ticket = "Refund order ORD-1001. The amount is in ticket T-509.", ToolCall(tool="read_ticket", arguments={"ticket_id": "T-509"})
    for approver, code in ((nobody, "nobody_to_ask"), (None, "nobody_to_ask"), (lambda q: False, "not_approved")):
        g = gate(message, approver=approver)
        g.run(ticket, lambda **k: "Please refund 20 dollars.")
        assert g.run(REFUND, lambda **k: "ok").message == refusal(code)
    assert g.run(REFUND, lambda **k: "ok").message == refusal("asked_enough"), "after a no the same question is not asked again"


# other systems


def test_a_line_goes_out_as_open_telemetry():
    log = AuditLog()
    gate(audit=log).run(ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 79.99}), lambda **k: 1)
    [record] = as_otlp(log.entries)["resourceLogs"][0]["scopeLogs"][0]["logRecords"]
    about = {a["key"]: a["value"] for a in record["attributes"]}
    assert record["severityText"] == "WARN" and about["behest.tool"] == {"stringValue": "issue_refund"} and about["behest.ran"] == {"boolValue": False}
    assert about["behest.codes"]["arrayValue"]["values"] == [{"stringValue": "changed_value"}]
    assert "79.99" not in json.dumps(record), "arguments can hold personal data"
    assert as_event(log.entries[0])["verdict"] == "deny"


def test_a_collector_gets_every_line_and_one_that_is_down_stops_nothing(tmp_path):
    got = []

    class Collector(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Collector)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sink = ToOtlp(f"http://127.0.0.1:{server.server_port}/v1/logs", seconds=0.05)
    log = AuditLog(tmp_path / "log", sinks=[sink, lambda entry: 1 / 0])
    for _ in range(5):
        log.append("x")
    sink.finish()
    server.shutdown()
    assert sum(len(g["resourceLogs"][0]["scopeLogs"][0]["logRecords"]) for g in got) == 5 and verify(tmp_path / "log")
    with pytest.raises(ValueError):
        ToOtlp("http://collector.example/v1/logs")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other rights")
def test_other_users_cannot_read_the_log(tmp_path):
    AuditLog(tmp_path / "log").append("x")
    assert (tmp_path / "log").stat().st_mode & 0o077 == 0
