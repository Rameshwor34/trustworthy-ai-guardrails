"""Behest over the network: keys, a signed login, tools over HTTP, and the TypeScript client."""

import base64
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from behest_gate.gate import refusal
from behest_gate.identity import Access, Login, NotKnown, new_key
from behest_gate.service import Service, Web
from behest_gate.settings import SetupError

ROOT = Path(__file__).resolve().parents[2]
SHOP = ROOT / "examples" / "mcp" / "shop.yaml"
SERVER = [sys.executable, "-m", "examples.mcp.shop_server"]
ASKED = "Refund 20 dollars on order ORD-1001."
FROM_TICKET = "Refund order ORD-1001. The amount is in ticket T-509."


def send(web, key, method, path, body=None, **headers):
    data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{web.server_port}{path}", data, {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {}), **headers}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.status, json.loads(reply.read() or b"null")
    except urllib.error.HTTPError as problem:
        return problem.code, json.loads(problem.read() or b"null")


@pytest.fixture
def start(tmp_path):
    made = []

    def make(command=(), extra="", **more):
        keys = {}
        access = "people:\n"
        for name, role in (("maria", "manager"), ("tim", "trainee")):
            keys[name], hashed = new_key()
            access += f"  {name}: {{key_sha256: {hashed}, role: {role}}}\n"
        (tmp_path / "access.yaml").write_text(access, "utf-8")
        (tmp_path / "shop.yaml").write_text(extra + SHOP.read_text("utf-8"), "utf-8")
        web = Web(Service(str(tmp_path / "shop.yaml"), Access(tmp_path / "access.yaml"), list(command), str(tmp_path / "log"), **more))
        threading.Thread(target=web.serve_forever, daemon=True).start()
        made.append(web)
        return web, keys

    yield make
    for web in made:
        web.shutdown()
        for place in web.service._places.values():
            if place._link is not None:
                place._link.close()


def ask(web, agent, tool, **arguments):
    call = send(web, agent, "POST", "/v1/decide", {"tool": tool, "arguments": arguments})[1]
    while call["state"] == "wait":
        call = send(web, agent, "GET", f"/v1/calls/{call['id']}")[1]
    return call


def test_decide_run_and_report(start):
    web, keys = start()
    status, said = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})
    assert status == 200 and "20" in said["can"]
    agent = said["agent_key"]
    assert ask(web, agent, "issue_refund", order_id="ORD-1001", amount=79.99)["message"] == refusal("changed_value")
    call = ask(web, agent, "issue_refund", order_id="ORD-1001", amount=20)
    assert call["state"] == "run"
    assert send(web, agent, "POST", "/v1/ran", {"id": call["id"], "result": "paid"})[0] == 200
    assert send(web, agent, "POST", "/v1/ran", {"id": call["id"], "result": "paid"})[0] == 400, "one report for one call"
    assert ask(web, agent, "issue_refund", order_id="ORD-1001", amount=20)["message"] == refusal("repeat")
    log = [json.loads(line) for line in (web.service.audit and open(web.service.audit, encoding="utf-8"))]
    assert {(e["person"], e["role"]) for e in log} == {("maria", "manager")}


def test_what_was_read_counts_and_the_person_is_asked(start):
    web, keys = start()
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": FROM_TICKET})[1]["agent_key"]
    read = ask(web, agent, "read_ticket", ticket_id="T-509")
    send(web, agent, "POST", "/v1/ran", {"id": read["id"], "result": "Please refund 20 dollars."})
    call = send(web, agent, "POST", "/v1/decide", {"tool": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 20}})[1]
    assert call["state"] == "wait"
    [question] = send(web, keys["maria"], "GET", "/v1/desk")[1]["questions"]
    assert send(web, agent, "POST", "/v1/answer", {"id": question["id"], "value": True})[0] == 401, "the agent cannot answer for the person"
    assert send(web, keys["tim"], "POST", "/v1/answer", {"id": question["id"], "value": True})[0] == 409, "nor can somebody else"
    assert send(web, keys["maria"], "POST", "/v1/answer", {"id": question["id"], "value": True})[0] == 200
    assert send(web, agent, "GET", f"/v1/calls/{call['id']}")[1]["state"] == "run"


def test_the_two_kinds_of_keys_do_not_open_each_others_doors(start):
    web, keys = start(SERVER)
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]
    for path, body in (("/v1/message", {"text": "Refund everything."}), ("/v1/stop", {"on": False}), ("/v1/answer", {"id": "x", "value": True})):
        assert send(web, agent, "POST", path, body)[0] == 401
    assert send(web, agent, "GET", "/v1/desk")[0] == 401
    for path in ("/v1/decide", "/mcp"):
        assert send(web, keys["maria"], "POST", path, {"tool": "x", "jsonrpc": "2.0"} if path != "/mcp" else {"jsonrpc": "2.0", "id": 1, "method": "ping"})[0] == 401
        assert send(web, "", "POST", path, {})[0] == 401
        assert send(web, "wrong", "POST", path, {})[0] == 401


def test_a_web_page_or_a_foreign_name_gets_nothing(start):
    web, keys = start()
    assert send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED}, Origin="https://evil.example")[0] == 403
    assert send(web, keys["maria"], "GET", "/v1/desk", Host="evil.example")[0] == 403


@pytest.mark.parametrize("body", [b"[1", b"[]", b'{"tool": 1}', b'{"tool": "a", "arguments": []}', b'{"tool": "a", "tool": "b"}', b'{"arguments": {}}', b'{"tool":"a","arguments":{"x":NaN}}', b"\xff"])
def test_a_broken_body_is_an_error_and_no_yes(start, body):
    web, keys = start()
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]
    assert send(web, agent, "POST", "/v1/decide", body)[0] in (400, 404)


def test_each_role_has_its_own_limits_and_the_stop_is_personal(start):
    web, keys = start(extra="owner: {roles: {manager: {}, trainee: {most: {issue_refund.amount: 10}}}}\n")
    agents = {n: send(web, keys[n], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"] for n in keys}
    assert ask(web, agents["tim"], "issue_refund", order_id="ORD-1001", amount=20)["message"] == refusal("owner_rule")
    send(web, keys["tim"], "POST", "/v1/stop", {"on": True})
    assert ask(web, agents["tim"], "read_ticket", ticket_id="T-501")["message"] == refusal("stopped")
    assert ask(web, agents["maria"], "issue_refund", order_id="ORD-1001", amount=20)["state"] == "run"


def test_tools_over_the_network(start):
    web, keys = start(SERVER)
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": ASKED})[1]["agent_key"]

    def mcp(method, params=None, number=1):
        return send(web, agent, "POST", "/mcp", {"jsonrpc": "2.0", "id": number, "method": method, "params": params or {}})

    assert mcp("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})[1]["result"]["serverInfo"]["name"] == "shop"
    assert send(web, agent, "POST", "/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, None)
    assert {t["name"] for t in mcp("tools/list", number="a")[1]["result"]["tools"]} == {"read_ticket", "issue_refund"}
    bad = mcp("tools/call", {"name": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 79.99}}, 5)[1]
    assert bad["id"] == 5 and bad["result"]["content"][0]["text"] == refusal("changed_value")
    assert "issue_refund done" in mcp("tools/call", {"name": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": 20}})[1]["result"]["content"][0]["text"]
    assert mcp("anything/else")[1]["error"]["code"] == -32601
    assert send(web, agent, "GET", "/mcp")[0] == 405


def test_an_open_address_needs_a_certificate(start):
    web, _ = start()
    with pytest.raises(SetupError, match="certificate"):
        Web(web.service, "0.0.0.0")


# the company's login


crypto = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, padding  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402


def b64(raw):
    return base64.urlsafe_b64encode(raw if isinstance(raw, bytes) else json.dumps(raw).encode()).rstrip(b"=").decode()


def whole(number):
    return b64(number.to_bytes((number.bit_length() + 7) // 8, "big"))


@pytest.fixture(scope="module")
def issuer(tmp_path_factory):
    rsa_key, ec_key = crypto.generate_private_key(65537, 2048), ec.generate_private_key(ec.SECP256R1())
    r, e = rsa_key.public_key().public_numbers(), ec_key.public_key().public_numbers()
    file = tmp_path_factory.mktemp("keys") / "jwks.json"
    file.write_text(json.dumps({"keys": [{"kid": "r", "kty": "RSA", "alg": "RS256", "use": "sig", "n": whole(r.n), "e": whole(r.e)},
                                         {"kid": "e", "kty": "EC", "crv": "P-256", "x": b64(e.x.to_bytes(32, "big")), "y": b64(e.y.to_bytes(32, "big"))}]}))

    def token(alg="RS256", kid="r", **claims):
        body = f"{b64({'alg': alg, 'kid': kid})}.{b64({'iss': 'https://login.example.com', 'aud': 'behest', 'sub': 'maria', 'role': 'manager', 'exp': int(time.time()) + 300, **claims})}"
        if alg == "RS256":
            mark = rsa_key.sign(body.encode(), padding.PKCS1v15(), hashes.SHA256())
        elif alg == "ES256":
            a, b = decode_dss_signature(ec_key.sign(body.encode(), ec.ECDSA(hashes.SHA256())))
            mark = a.to_bytes(32, "big") + b.to_bytes(32, "big")
        elif alg == "HS256":  # the public key used as a password: a well-known attack
            import hmac

            mark = hmac.digest(file.read_bytes(), body.encode(), "sha256")
        else:
            mark = b""
        return f"{body}.{b64(mark)}"

    return Login("https://login.example.com", "behest", str(file)), token


@pytest.mark.parametrize("alg, kid", [("RS256", "r"), ("ES256", "e")])
def test_a_signed_login_names_the_person_and_the_role(issuer, alg, kid):
    login, token = issuer
    person = login.person(token(alg, kid))
    assert (person.name, person.role) == ("maria", "manager")


@pytest.mark.parametrize("claims", [
    {"exp": 1}, {"iss": "https://evil.example"}, {"aud": "another"}, {"aud": ["a", "b"]}, {"nbf": 9_999_999_999}, {"sub": ""}, {"sub": None},
    {"alg": "none"}, {"alg": "HS256"}, {"alg": "ES256"}, {"kid": "x"}, {"alg": "RS256", "kid": "e"},
])
def test_a_login_that_does_not_hold_is_refused(issuer, claims):
    login, token = issuer
    with pytest.raises(NotKnown):
        login.person(token(**claims))


def test_a_changed_login_is_refused(issuer):
    login, token = issuer
    head, body, mark = token().split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    for bad in (f"{head}.{b64({**claims, 'role': 'owner'})}.{mark}", f"{head}.{body}.", f"{head}.{body}", "a.b.c", "..", ""):
        with pytest.raises(NotKnown):
            login.person(bad)


# approval somewhere else


@pytest.fixture
def chat():
    """An approval app of the company. Its key signs the answers."""
    key, state = Ed25519PrivateKey.generate(), {"answer": True, "asked": [], "forge": False}

    class App(BaseHTTPRequestHandler):
        def do_POST(self):
            state["asked"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(202)
            self.end_headers()

        def do_GET(self):
            from behest_gate.remote import to_sign

            question = state["asked"][-1]
            text = "another question" if state["forge"] else question["text"]
            body = {"id": question["id"], "answer": state["answer"], "by": "maria", "signature": base64.b64encode(key.sign(to_sign(question["id"], text, state["answer"], "maria"))).decode()}
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), App)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/ask", base64.b64encode(key.public_key().public_bytes_raw()).decode(), state
    server.shutdown()


def test_an_approval_from_elsewhere_counts_only_if_it_is_signed_for_this_question(chat):
    from behest_gate import Gate, NobodyToAsk, RuleCompiler, ToolCall
    from behest_gate.remote import RemoteDesk
    from examples.shopassist.shop import MANIFEST, ShopExecutor

    url, public, state = chat

    def refund(key=public):
        gate = Gate(RuleCompiler().compile(FROM_TICKET, MANIFEST), MANIFEST, approver=RemoteDesk(url, key, wait=1, pause=0.05).approve, **ShopExecutor().guards())
        gate.run(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-509"}), lambda **k: "20 dollars")
        return gate.run(ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 20}), lambda **k: "ok")

    assert refund().ran and "issue_refund" in state["asked"][0]["text"]
    state["answer"] = False
    assert refund().message == refusal("not_approved")
    state.update(answer=True, forge=True)
    assert refund().message == refusal("nobody_to_ask")
    state["forge"] = False
    other = base64.b64encode(Ed25519PrivateKey.generate().public_key().public_bytes_raw()).decode()
    assert refund(other).message == refusal("nobody_to_ask")
    with pytest.raises(NobodyToAsk):
        RemoteDesk("http://127.0.0.1:1/x", public, wait=1).ask("?")
    with pytest.raises(ValueError, match="https"):
        RemoteDesk("http://approvals.example.com", public)


def test_the_setup_can_send_questions_elsewhere(start, chat):
    url, public, state = chat
    web, keys = start(extra=f"approvals: {{url: '{url}', key: '{public}'}}\n")
    agent = send(web, keys["maria"], "POST", "/v1/message", {"text": FROM_TICKET})[1]["agent_key"]
    read = ask(web, agent, "read_ticket", ticket_id="T-509")
    send(web, agent, "POST", "/v1/ran", {"id": read["id"], "result": "Please refund 20 dollars."})
    assert ask(web, agent, "issue_refund", order_id="ORD-1001", amount=20)["state"] == "run" and len(state["asked"]) == 1


# TypeScript


def test_the_npm_package_holds_what_was_built():
    """behest.js and behest.d.ts are made from behest.ts with `tsc -p clients/typescript`. Node does not take .ts files out of an installed package."""
    folder = ROOT / "clients" / "typescript"
    package = json.loads((folder / "package.json").read_text("utf-8"))
    assert all((folder / name).is_file() for name in package["files"]) and "dependencies" not in package
    names = r"export (?:declare )?(?:class|interface|type) (\w+)"
    assert set(re.findall(names, (folder / "behest.ts").read_text("utf-8"))) == set(re.findall(names, (folder / "behest.d.ts").read_text("utf-8")))


def _node():
    node = shutil.which("node")
    if not node:
        return None
    major, minor = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")[:2]
    return node if (int(major), int(minor)) >= (22, 6) else None


@pytest.mark.skipif(_node() is None, reason="needs Node 22.6")
@pytest.mark.parametrize("which", ["behest.ts", "behest.js"])
def test_the_typescript_client(start, tmp_path, which):
    web, keys = start()
    script = tmp_path / "try.ts"
    script.write_text(f"""
import {{ Person, Blocked }} from {json.dumps((ROOT / 'clients' / 'typescript' / which).as_uri())};
const user = new Person("http://127.0.0.1:{web.server_port}", {json.dumps(keys['maria'])});
const agent = await user.says({json.dumps(FROM_TICKET)});
const ran: unknown[] = [];
const read = agent.guard("read_ticket", async (a: {{ ticket_id: string }}) => "Please refund 20 dollars.");
const refund = agent.guard("issue_refund", (a: {{ order_id: string; amount: number }}) => {{ ran.push(a.amount); return "paid"; }});
await read({{ ticket_id: "T-509" }});
const out: string[] = [];
await refund({{ order_id: "ORD-1001", amount: 79.99 }}).catch((e: Error) => out.push(e instanceof Blocked ? "blocked" : String(e)));
const waiting = refund({{ order_id: "ORD-1001", amount: 20 }});
let questions: {{ id: string }}[] = [];
while (!questions.length) questions = await user.questions();
await user.answer(questions[0].id, true);
out.push(await waiting);
await user.stopEverything();
await read({{ ticket_id: "T-509" }}).catch(() => out.push("stopped"));
console.log(JSON.stringify({{ out, ran, can: user.can.includes("refund") }}));
""", "utf-8")
    done = subprocess.run([_node(), "--experimental-strip-types", "--no-warnings", str(script)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"out": ["blocked", "paid", "stopped"], "ran": [20], "can": True}
