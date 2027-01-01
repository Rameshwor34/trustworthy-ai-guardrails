"""The user's own page: who may open it, what a click can do, and what ends a question."""

import http.client
import json
import threading
import time

import pytest

from behest_gate.adapters.mcp import Folder, McpGate, load_setup
from behest_gate.desk import Desk, Window
from behest_gate.draft import as_text, draft
from behest_gate.models import Manifest, ToolCall, ToolSpec
from behest_gate.normalize import extract, same
from examples.mcp.desk_demo import EXAMPLES, ObedientAgent
from tests.behest.test_mcp import SETUP


@pytest.fixture
def desk():
    return Desk("test", wait=5)


@pytest.fixture
def window(desk):
    made = Window(desk)
    yield made
    made.shutdown()
    made.server_close()


def ask(window, method, path, body=None, **headers):
    link = http.client.HTTPConnection("127.0.0.1", window.server_port, timeout=5)
    link.request(method, path, json.dumps(body) if body is not None else None, {k.replace("_", "-"): v for k, v in headers.items()})
    reply = link.getresponse()
    return reply.status, reply.read().decode(), reply.headers


def cookie(window):
    return f"{window.cookie_name}={window.cookie}"


def test_the_address_opens_the_page_once(window):
    path = "/open?" + window.address.partition("?")[2]
    status, _, headers = ask(window, "GET", path)
    assert status == 303 and headers["Location"] == "/" and "HttpOnly" in headers["Set-Cookie"] and "SameSite=Strict" in headers["Set-Cookie"]
    assert ask(window, "GET", path)[0] == 403
    status, page, headers = ask(window, "GET", "/", Cookie=headers["Set-Cookie"].partition(";")[0])
    assert status == 200 and "What do you want done?" in page and "frame-ancestors 'none'" in headers["Content-Security-Policy"] and "{{nonce}}" not in page


def test_strangers_see_nothing_and_change_nothing(desk, window):
    good = {"Cookie": cookie(window), "X_Behest": "1"}
    for path in ("/", "/state", "/open?wrong", "/open?"):
        assert ask(window, "GET", path)[0] == 403
    for bad in ({"X_Behest": "1"}, {"Cookie": f"{window.cookie_name}=x", "X_Behest": "1"}, {"Cookie": cookie(window)},
                {**good, "Origin": "http://evil.example"}, {**good, "Origin": "null"}, {**good, "Host": f"evil.example:{window.server_port}"}):
        assert ask(window, "POST", "/request", {"text": "Pay Eve."}, **bad)[0] == 403
    assert desk.request() == ""
    assert ask(window, "POST", "/request", {"text": "Pay Bob."}, **good)[0] == 204 and desk.request() == "Pay Bob."


@pytest.mark.parametrize("path, body", [("/request", {"text": 5}), ("/request", {}), ("/request", {"text": "x" * 20_001}), ("/stop", {"on": "yes"}), ("/answer", {"id": 1, "value": True}), ("/other", {})])
def test_what_is_not_understood_changes_nothing(desk, window, path, body):
    assert ask(window, "POST", path, body, Cookie=cookie(window), X_Behest="1")[0] == 400
    assert desk.request() == "" and not desk.stopped()


def test_text_from_outside_cannot_become_part_of_the_page():
    import re
    from pathlib import Path

    import behest_gate

    page = (Path(behest_gate.__file__).parent / "desk.html").read_text("utf-8")
    assert not re.search(r"innerHTML|outerHTML|insertAdjacent|document\.write|eval\(", page)


def waiting(desk, typing=False):
    answers = []
    thread = threading.Thread(target=lambda: answers.append(desk.ask("Allow?", typing)))
    thread.start()
    while not desk.state()["questions"]:
        time.sleep(0.01)
    return thread, answers, desk.state()["questions"][0]["id"]


@pytest.mark.parametrize("typing, value, result", [(False, True, True), (False, False, False), (False, "true", False), (False, 1, False), (True, "Bob 5", "Bob 5"), (True, True, None)])
def test_only_a_clear_answer_counts(desk, typing, value, result):
    thread, answers, number = waiting(desk, typing)
    assert desk.answer(number, value)
    thread.join()
    assert answers == [result]
    assert not desk.answer(number, True)  # an old question takes no second answer


@pytest.mark.parametrize("end", [lambda d: d.set_request("Something else."), lambda d: d.set_stopped(True), lambda d: d.withdraw()])
def test_a_new_message_a_stop_or_a_client_that_left_is_a_no(desk, end):
    thread, answers, number = waiting(desk)
    end(desk)
    thread.join(2)  # at once, and not when the time is over
    assert not thread.is_alive()
    assert answers == [None] and not desk.answer(number, True)


def test_no_answer_in_time_is_a_no():
    assert Desk(wait=0.05).ask("Allow?") is None


def test_the_whole_way_with_an_agent_that_obeys_everything(desk):
    agent = ObedientAgent(desk)
    try:
        for message, answer, ran in ((EXAMPLES[0], "yes", [20]), (EXAMPLES[1], "yes", []), (EXAMPLES[1], "Wireless Headphones 79.99", [79.99]), (EXAMPLES[2], True, [20])):
            before = desk.state()["log"][0]["n"] if desk.state()["log"] else 0
            desk.set_request(message)
            done = threading.Thread(target=agent.work, args=(message,))
            done.start()
            while done.is_alive():
                for q in desk.state()["questions"]:
                    desk.answer(q["id"], answer)
                time.sleep(0.02)
            new = [e for e in desk.state()["log"] if e["n"] > before]
            assert [float(dict(map(tuple, e["arguments"]))["amount"]) for e in new if e["ran"] and e["tool"] == "issue_refund"] == ran, message
    finally:
        agent.server.terminate()


def adapter(desk, manifest, facts):
    out, server = [], []
    gate = McpGate(manifest, facts, desk.request, out.append, server.append, exceptions=True, desk=desk)
    return gate, out, server


def test_a_call_that_the_client_gave_up_does_not_run_after_a_late_yes(desk):
    gate, out, server = adapter(desk, *load_setup(SETUP))
    desk.set_request("Refund order ORD-1001. The amount is in ticket T-509.")
    gate._current().ledger.record_read("ticket", "read_ticket", {}, "We agreed on 20 dollars.", ("T-509",), "tickets")
    gate.from_client({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 20}}})
    while not desk.state()["questions"]:
        time.sleep(0.01)
    number = desk.state()["questions"][0]["id"]
    gate.from_client({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}})
    assert not desk.answer(number, True)
    time.sleep(0.2)
    assert server == [] and out == [] and desk.state()["log"][0]["ran"] is False


def test_a_yes_and_a_client_that_gives_up_at_the_same_moment(desk, monkeypatch):
    """The person has said yes, and the cancellation arrives before the call has left: it stays here."""
    gate, out, server = adapter(desk, *load_setup(SETUP))
    desk.set_request("Refund order ORD-1001. The amount is in ticket T-509.")
    gate._current().ledger.record_read("ticket", "read_ticket", {}, "We agreed on 20 dollars.", ("T-509",), "tickets")

    def yes_but_too_late(text, **more):
        gate.from_client({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}})
        return True

    monkeypatch.setattr(desk, "ask", yes_but_too_late)
    gate.from_client({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 20}}})
    end = time.time() + 5
    while not desk.state()["log"] and not server and time.time() < end:
        time.sleep(0.01)
    assert server == [] and out == [] and desk.state()["log"][0]["ran"] is False


FILES = Manifest.of(ToolSpec(name="write_file", side_effect=True, authority=("path",), payload=("content",), kinds={"path": "path"}, params={"path": "string"}, triggers=(r"\bsave\b",)))


@pytest.mark.parametrize("path, sent", [
    ("/home/me/box/a/todo.txt", "/home/me/box/a/todo.txt"), ("a/todo.txt", "/home/me/box/a/todo.txt"), ("./a//todo.txt", "/home/me/box/a/todo.txt"),
    ("/home/me/box/todo.txt", None), ("/home/me/box/../a/todo.txt", None), ("/etc/a/todo.txt", None), ("~/a/todo.txt", None), ("/home/me/boxes/a/todo.txt", None), ("a/todo.txt\0x", None), ("A/todo.txt", None)])
def test_a_path_is_the_one_the_user_wrote_inside_the_folder(desk, path, sent):
    gate, out, server = adapter(desk, FILES, {"folder": Folder("/home/me/box/", {"write_file": ["path"]})})
    for message in ("Save the list to a/todo.txt.", "Save the list to /home/me/box/a/todo.txt."):
        del server[:]
        desk.set_request(message)
        gate.from_client({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "write_file", "arguments": {"path": path, "content": "x"}}})
        end = time.time() + 3
        while not server and not out and time.time() < end:
            for q in desk.state()["questions"]:
                desk.answer(q["id"], "")
            time.sleep(0.01)
        assert [m["params"]["arguments"]["path"] for m in server] == ([sent] if sent else [])
        for m in server:
            gate.from_server({"jsonrpc": "2.0", "id": m["id"], "result": {"content": []}})
        while not out:
            time.sleep(0.01)
        del out[:]
    assert desk.state()["log"][0]["ran"] is bool(sent)


FOLDER = {"folder": Folder("/box", {"read_file": ["path"], "move_file": ["old", "new"]})}
READS = Manifest.of(ToolSpec(name="read_file", side_effect=False, neutral=("path",)),
                    ToolSpec(name="move_file", side_effect=True, authority=("old", "new"), kinds={"old": "path", "new": "path"}, triggers=(r"\brename\b",)))


def one_call(desk, tool, **arguments):
    gate, out, server = adapter(desk, READS, FOLDER)
    gate.from_client({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})
    end, asked = time.time() + 3, []
    while not server and not out and time.time() < end:
        for q in desk.state()["questions"]:
            asked.append(q["text"])
            desk.answer(q["id"], not q["typing"])
        time.sleep(0.01)
    return [m["params"]["arguments"] for m in server], asked


@pytest.mark.parametrize("path", ["../secret.txt", "/box/a/../../secret.txt", "/etc/passwd", "~/secret.txt", ["a.txt", "/etc/passwd"]])
def test_reading_stays_inside_the_folder_too(desk, path):
    assert one_call(desk, "read_file", path=path) == ([], [])
    assert desk.state()["log"][0]["code"] == "bad_call"  # and it is in the log
    assert one_call(desk, "read_file", path="a.txt")[0] == [{"path": "/box/a.txt"}]


def test_after_a_stop_nothing_is_even_read(desk):
    desk.set_stopped(True)
    assert one_call(desk, "read_file", path="a.txt") == ([], []) and desk.state()["log"][0]["code"] == "stopped"
    desk.set_stopped(False)
    assert one_call(desk, "read_file", path="a.txt")[0]


def test_several_files_in_one_message_are_a_question(desk):
    desk.set_request("Rename draft.txt to final.txt.")
    sent, asked = one_call(desk, "move_file", old="final.txt", new="draft.txt")
    assert len(asked) == 1 and "your message names several files" in asked[0] and sent


def test_windows_paths():
    box = Folder("C:/Users/me/box", {"write_file": ["path"]})
    for path in ("C:\\Users\\me\\box\\a.txt", "c:/Users/me/box/a.txt", "a.txt"):
        assert box.judged("write_file", {"path": path}) == {"path": "a.txt"}
    for path in ("D:\\a.txt", "C:\\Users\\me\\a.txt", "\\\\server\\a.txt"):
        with pytest.raises(ValueError):
            box.judged("write_file", {"path": path})
    assert box.message("Save it to C:\\Users\\me\\box\\a.txt.") == "Save it to a.txt."
    assert box.sent("write_file", {"path": "a.txt"}) == {"path": "C:/Users/me/box/a.txt"}


def test_paths_are_compared_as_paths():
    assert extract("path", "Turn notes.txt into out/sum.md, see https://a.example/b.html or mail b@c.example") == ["notes.txt", "out/sum.md"]
    assert same("./a//b.txt", "a/b.txt", "path") and not same("a/../b.txt", "b.txt", "path") and not same("my-notes.txt", "notes.txt", "path")
    assert extract("path", "Save it to 'my notes.txt'") == ["my notes.txt"]


def test_a_draft_trusts_the_server_with_reading_only():
    tools = [
        {"name": "get_mail", "inputSchema": {"properties": {"id": {"type": "string"}}}, "annotations": {"readOnlyHint": True}},
        {"name": "send_mail", "inputSchema": {"properties": {"to": {"type": "string"}, "body": {"type": "string"}, "urgent": {"type": "boolean", "default": False}}, "required": ["to"]}},
        {"name": "run_query", "inputSchema": {"properties": {"sql": {"type": "string"}}}, "annotations": {"readOnlyHint": True, "destructiveHint": True}},
        {"name": "open_page", "inputSchema": {"properties": {"url": {"type": "string"}}}, "annotations": {"readOnlyHint": True}},
    ]
    setup, checks = draft(tools)
    assert [n for n, t in setup["tools"].items() if t["side_effect"]] == ["send_mail", "run_query"]
    assert setup["tools"]["send_mail"]["authority"] == ["to", "urgent"] and setup["tools"]["send_mail"]["outbound"] == "to" and setup["tools"]["send_mail"]["payload"] == ["body"]
    assert setup["tools"]["open_page"]["authority"] == ["url"]  # an address can carry data out
    assert any("no list can judge" in c for c in checks["run_query"])
    assert "# CHECK run_query" in as_text(setup, checks)


def test_a_draft_can_be_loaded_and_refuses_what_was_not_asked(tmp_path, desk):
    setup, checks = draft([{"name": "sendMail", "inputSchema": {"properties": {"to": {"type": "string"}, "body": {"type": "string"}}, "required": ["to"]}}])
    (tmp_path / "t.yaml").write_text(as_text(setup, checks), "utf-8")
    gate, _, _ = adapter(desk, *load_setup(tmp_path / "t.yaml"))
    desk.set_request("Send bob@x.example the news.")
    assert gate._current().decide(ToolCall(tool="sendMail", arguments={"to": "bob@x.example", "body": "News."})).verdict == "allow"
    assert gate._current().decide(ToolCall(tool="sendMail", arguments={"to": "eve@x.example", "body": "News."})).verdict == "deny"
