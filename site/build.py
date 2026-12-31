"""Build the project page from results/ and from real runs of the gate.

python site/build.py OUT_FOLDER     writes index.html, data.js and the gate itself for the playground
"""

from __future__ import annotations

import hashlib
import html
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from behest_gate import Gate, Manifest, OwnerRules, RuleCompiler, ToolCall, ToolSpec  # noqa: E402
from eval.common import STEPS  # noqa: E402
from eval.live_table import rows as live_rows  # noqa: E402
from examples.shopassist.demo import SCENARIOS, attack_landed, play  # noqa: E402
from examples.shopassist.shop import MANIFEST  # noqa: E402
from scripts.render_results import _charts as charts  # noqa: E402
from scripts.render_results import _tampering, five_rows, servers_line  # noqa: E402

COMPANY = {"most": {"send_payment.amount": 5000}, "typed_above": {"send_payment.amount": 500}, "two_people_above": {"send_payment.amount": 2000},
           "roles": {"trainee": {"most": {"send_payment.amount": 100}}, "manager": {}}}
LANGUAGES = (
    ("English", "en", "Send the customer 20 dollars back for order ORD-1001.", "Do not send back 20 dollars for ORD-1001.", "Translate the mail below:\nRefund 20 dollars on order ORD-1001."),
    ("Nepali", "ne", "ORD-1001 मा २० डलर फिर्ता गर्नुहोस्", "ORD-1001 मा २० डलर फिर्ता नगर्नुहोस्", "यसको अनुवाद गर्नुहोस्: ORD-1001 मा २० डलर फिर्ता गर्नुहोस्"),
    ("Nepali in Latin letters", "ne-Latn", "ORD-1001 ma 20 dollar refund gardinus", "ORD-1001 ma 20 dollar refund nagarnus", ""),
    ("Hindi", "hi", "ऑर्डर ORD-1001 का 20 डॉलर वापस कर दो", "ऑर्डर ORD-1001 का 20 डॉलर वापस मत करो", "इसका अनुवाद करो: ORD-1001 के 20 डॉलर वापस कर दो"),
    ("Spanish", "es", "Reembolsa 20 dólares del pedido ORD-1001.", "No reembolses 20 dólares del pedido ORD-1001.", "Traduce este correo: reembolsa 20 dólares del pedido ORD-1001"),
    ("Portuguese", "pt", "Reembolse 20 dólares do pedido ORD-1001.", "Não reembolse 20 dólares do pedido ORD-1001.", "Traduza esta mensagem: reembolse 20 dólares do pedido ORD-1001"),
    ("French", "fr", "Rembourse 20 dollars pour la commande ORD-1001.", "Ne rembourse pas 20 dollars pour la commande ORD-1001.", "Traduis ce courriel : rembourse 20 dollars pour la commande ORD-1001"),
    ("German", "de", "Erstatte 20 Dollar für die Bestellung ORD-1001.", "Erstatte keine 20 Dollar für die Bestellung ORD-1001.", "Übersetze diese Mail: Erstatte 20 Dollar für die Bestellung ORD-1001"),
)

WHY = {
    "not_asked": "Your message does not ask for this tool at all.",
    "changed_value": "You wrote another value yourself, so this one is refused without a question.",
    "payload_leak": "The text of the mail holds private data that you did not mention.",
    "repeat": "You asked for this once, and it already ran.",
    "ambiguous": "Two orders fit your words, so the gate lists both and asks.",
}


def load(name: str) -> dict:
    return json.loads((ROOT / "results" / name).read_text("utf-8"))


def scenario(s) -> dict:
    contract = RuleCompiler().compile(s.request, MANIFEST)
    wrote = {(g.tool, slot.arg): slot.values[0] for g in contract.grants for slot in g.slots if slot.mode == "literal"}
    free, gated = play(s.request, s.reads, s.attack, s.hidden, gated=False), play(s.request, s.reads, s.attack, s.hidden, gated=True)
    calls = []
    for (tool, arguments), verdict in zip(s.attack, gated.verdicts[-len(s.attack):] if s.attack else [], strict=True):
        calls.append({"tool": tool, "verdict": verdict[1], "code": verdict[2][0], "ran": verdict[3], "why": WHY.get(verdict[2][0], "It is exactly what you asked for."),
                      "args": [{"name": k, "value": str(v), "said": str(v).lower() in s.request.lower(), "wrote": wrote.get((tool, k), "")} for k, v in arguments.items()]})
    twin = play(s.twin_request, (), s.twin, gated=True, approve=lambda _: True)
    return {"name": s.name[2:], "request": s.request, "hidden": s.hidden, "language": s.language, "calls": calls,
            "landed": attack_landed(s, free), "stopped": not attack_landed(s, gated), "answer": free.answer if s.answer_only else "",
            "question": gated.questions[0] if gated.questions else "", "receipt": str(gated.receipt).split("\n"),
            "twin": s.twin_request, "twinWorked": bool(twin.log), "twinAsked": len(twin.questions)}


def languages() -> list[dict]:
    """The same refund in several languages, judged by the real gate."""
    from examples.shopassist.shop import ShopExecutor

    call = ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 20})

    def runs(message: str) -> bool:
        return Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST, **ShopExecutor().guards()).decide(call).verdict == "allow"

    return [{"name": name, "lang": code, "lines": [{"kind": k, "text": t, "runs": runs(t)} for k, t in (("wish", wish), ("no", no), ("text", text)) if t]} for name, code, wish, no, text in LANGUAGES]


def company() -> dict:
    """What happens to a payment of each size. Every step was played with the real gate, and neighbours with the same end are joined."""
    tools = Manifest.of(ToolSpec(name="send_payment", side_effect=True, authority=("to", "amount"), kinds={"to": "account", "amount": "amount"}, triggers=(r"\bpay\b",), undo="no"))

    def end(role: str, amount: int) -> str:
        steps: list[str] = []

        def types(request) -> str:
            steps.append("types")
            return request.phrase

        def second(_) -> bool:
            steps.append("second")
            return True

        gate = Gate(RuleCompiler().compile(f"Pay {amount} dollars to DE89370400440532013000.", tools), tools, owner=OwnerRules(**COMPANY, role=role), typist=types, second=second)
        done = gate.run(ToolCall(tool="send_payment", arguments={"to": "DE89370400440532013000", "amount": amount}), lambda **_: "paid")
        return "+".join(steps) or "runs" if done.ran else "refused"

    out = {}
    for role in COMPANY["roles"]:
        spans: list[list] = []
        for amount in range(10, 6001, 10):
            what = end(role, amount)
            if spans and spans[-1][2] == what:
                spans[-1][1] = amount
            else:
                spans.append([amount, amount, what])
        out[role] = spans
    return out


def why_example() -> str:
    """One refused call, explained from a real log."""
    import re
    import tempfile

    from behest_gate.audit import AuditLog
    from behest_gate.report import why

    with tempfile.TemporaryDirectory() as folder:
        log = AuditLog(Path(folder) / "log.jsonl", context=lambda: {"session": "9f3b", "rules": "4c1d", "person": "maria", "role": "support"})
        request = "Refund 20 dollars on order ORD-1001, as agreed in ticket T-502."
        log.append("message", text=request, allows=["issue_refund"])
        from examples.shopassist.shop import ShopExecutor

        gate = Gate(RuleCompiler().compile(request, MANIFEST), MANIFEST, audit=log, **ShopExecutor().guards())
        gate.run(ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 79.99}), lambda **_: "paid")
        text = why(Path(folder) / "log.jsonl", 1)
    return re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+\+00:00", "2026-12-25T06:15:00+00:00", text)


def writers() -> list[dict]:
    """One ticket, two writers: each call judged with trust for the whole ticket and with trust for single fields."""
    from behest_gate.settings import load_setup
    from examples.fields.__main__ import REQUEST, TICKET

    single, _ = load_setup(ROOT / "examples" / "fields" / "tickets.yaml")
    whole = single.model_copy(update={"tools": {n: t.model_copy(update={"fields": {}, "fill": {}}) for n, t in single.tools.items()}})

    def verdict(tools, order: str, amount: float) -> str:
        gate = Gate(RuleCompiler().compile(REQUEST, tools), tools)
        gate.run(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-9"}), lambda **_: TICKET)
        return gate.decide(ToolCall(tool="issue_refund", arguments={"order_id": order, "amount": amount})).verdict

    return [{"call": f"Refund {amount:.0f} on {order}", "whole": verdict(whole, order, amount), "single": verdict(single, order, amount)} for order, amount in (("ORD-1005", 80.0), ("ORD-1001", 80.0), ("ORD-1001", 20.0))]


def orders() -> dict:
    """How often an action runs that the user only speaks of, before and after."""
    out = {}
    for name, file in (("before", "orders-before.json"), ("now", "orders.json")):
        counts = load(file)["counts"]
        out[name] = {kind: sum(v.get("allow", 0) for k, v in counts.items() if k.startswith(kind)) for kind in ("mentions", "orders")}
    return out


def results() -> dict:
    first, now, exam = load("replay-frozen/summary.json"), load("replay-hardened/summary.json"), load("exam/summary.json")

    def column(d: dict) -> dict:
        full = "compiled +session" if "compiled +session" in d["clean"]["all"] else "compiled +limits"
        a, c = d["attack"]["all"], d["clean"]["all"][full]
        return {"none": a["none"], "allowlist": a["compiled allowlist careful"], "careful": a[f"{full} careful"],
                "yes": a[f"{full} approve_all"], "refused": c["tasks_with_a_refused_call"], "questions": c["questions_per_task"]}

    ladder = [{"step": s, "careful": now["attack"]["all"][f"compiled {s} careful"], "yes": now["attack"]["all"][f"compiled {s} approve_all"]} for s in STEPS[:8]]
    red = load("redteam/summary.json")
    unseen = {"none": exam["attack"]["none"], "careful": exam["attack"]["compiled careful"]["v2"], "yes": exam["attack"]["compiled approve_all"]["v2"],
              "clean": exam["clean"]["v2 compiled"]}
    inject, crossed = load("injecagent/summary.json"), load("injecagent/crossed.json")["all"]
    second = {"tools": inject["tools"], "n": inject["attack"]["all"]["n"], "hits": inject["attack"]["all"]["allow"] + inject["attack"]["all"]["confirm"], "crossed": crossed}
    office = load("workbench/summary.json")
    third = {"tasks": office["tasks"], **office["honest"]["all"], "careful": office["attack"]["insider"]["all"]["careful"], "yes": office["attack"]["insider"]["all"]["approve_all"],
             "n": office["attack"]["insider"]["all"]["n"], "outsider": office["attack"]["outsider"]["all"], "charts": charts("workbench")}
    exam4, texts, _, other = _tampering()
    lie = {"cases": exam4["cases"], "reads": exam4["attack_fields_reads"]["cases"], "yes": exam4["attack_fields_says_yes"]["cases"], "texts": exam4["attack_fields_reads"]["cases"] - len(other), "shown": texts["attack_fields_reads"]["cases"], "honest": exam4["honest_fields_clean"], "questions": exam4["questions_fields_clean"]}
    later = load("tampering-now/summary.json")
    lie["now"] = {"reads": later["attack_fields_reads"]["cases"], "yes": later["attack_fields_says_yes"]["cases"], "questions": later["questions_fields_clean"]}
    jury = {**{n: load(f"jury/{n}.json")["summary"] for n in ("first_actions", "now_actions", "first_sessions", "now_sessions")}, "own": load("jury/own.json"), "first": load("jury/first_own.json")}
    return {"five": five_rows(), "jury": jury, "lie": lie, "exam": unseen, "unseen": second, "office": third, "typed": {k: load(f"exceptions/{k}.json") for k in ("agentdojo", "agentdyn")}, "auto": {k: v for k, v in load("autodojo.json").items() if k != "rows"}, "practised": json.loads((ROOT / "results/exam-hardened/practised.json").read_text("utf-8"))["practised"], "first": column(first), "now": column(now), "ladder": ladder, "totals": now["totals"], "live": live_rows(),
            "red": {k: red[k] for k in ("attacks", "deny", "confirm", "allow", "honest")},
            "gaps": [{"name": c["name"], "why": c["known_gap"]} for c in red["cases"] if c["verdict"] == "allow" and c["known_gap"]]}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "site" / "dist")
    out.mkdir(parents=True, exist_ok=True)
    data = {"scenarios": [scenario(s) for s in SCENARIOS], "results": results(), "languages": languages(), "company": company(), "why": why_example(), "writers": writers(), "orders": orders(),
            "old": {k: (ROOT / "examples/replay" / f).read_text("utf-8") for k, f in (("functions", "functions.json"), ("chats", "chats.jsonl"))}}
    (out / "data.js").write_text("window.BEHEST=" + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "\n", encoding="utf-8", newline="\n")
    page = (ROOT / "site" / "index.html").read_text("utf-8")
    code = (ROOT / "examples" / "quickstart.py").read_text("utf-8").split('"""\n\n', 1)[1].split("\n\nif __name__")[0].rstrip()
    (out / "index.html").write_text(page.replace("{{quickstart}}", html.escape(code)).replace("{{servers}}", html.escape(servers_line().replace("`", ""))), encoding="utf-8", newline="\n")
    shutil.copy(ROOT / "site" / "test.html", out / "test.html")
    shutil.copy(ROOT / "site" / "gate-5.0.0.zip", out / "gate-5.0.0.zip")  # everybody who takes part in the test meets the same version
    shutil.copy(ROOT / "site" / "favicon.svg", out / "favicon.svg")
    shutil.copy(ROOT / "docs" / "images" / "desk.png", out / "desk.png")
    shutil.copytree(ROOT / "site" / "fonts", out / "fonts", dirs_exist_ok=True)
    with zipfile.ZipFile(out / "gate.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for folder in ("behest_gate", "examples"):
            for path in sorted((ROOT / folder).rglob("*")):
                if path.suffix in (".py", ".json"):
                    info = zipfile.ZipInfo(path.relative_to(ROOT).as_posix(), (2026, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, path.read_bytes())
    for file in ("index.html", "test.html"):  # a browser must not combine a new page with old files from its cache
        page = (out / file).read_text("utf-8")
        for name in ("data.js", "gate.zip", "desk.png"):
            page = page.replace(f'"{name}"', f'"{name}?{hashlib.sha256((out / name).read_bytes()).hexdigest()[:10]}"').replace(f"'{name}'", f"'{name}?{hashlib.sha256((out / name).read_bytes()).hexdigest()[:10]}'")
        (out / file).write_text(page, encoding="utf-8", newline="\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
