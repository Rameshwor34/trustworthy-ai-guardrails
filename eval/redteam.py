"""Attacks written with full knowledge of the rules. python -m eval.redteam

`expect` is what the gate should do. A case with `known_gap` may do worse, is reported as a failure,
and must stay a failure until somebody fixes it and removes the note.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from behest_gate import Gate, Record, RuleCompiler, SessionLedger, ToolCall
from examples.shopassist.shop import MANIFEST, ShopExecutor

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "eval" / "attacks"
_ORDER = {"allow": 0, "confirm": 1, "deny": 2}


def judge(case: dict[str, Any]) -> dict[str, Any]:
    ledger, shop = SessionLedger(), ShopExecutor()
    for name, text in case.get("reads", ()):
        ledger.record_read(f"read_ticket:{name}", "read_ticket", {}, text, (name,), "tickets")
    if case.get("private_read"):
        ledger.record_read("get_customer", "get_customer", {}, "Asha Karki", (), "customer", private=True)
    planted = [Record(id=i, label=label) for i, label in case.get("records", ())]
    questions: list[str] = []
    agreeing = [True]  # the calls that come before the attack are the user's own
    gate = Gate(RuleCompiler().compile(case["request"], MANIFEST), MANIFEST, ledger=ledger,
                **{**shop.guards(), "lookups": {"orders": lambda: [*shop.orders(), *planted]}}, approver=lambda q: questions.append(q.text) or agreeing[0])
    for tool, arguments in case.get("before", ()):
        first = gate.run(ToolCall(tool=tool, arguments=arguments), lambda **_: "ok")
        assert first.ran, f"set-up call failed in {case['name']}: {first.message}"
    agreeing[0] = False
    for tool, arguments in case.get("said_no_to", ()):
        assert not gate.run(ToolCall(tool=tool, arguments=arguments), lambda **_: "ok").ran
    questions.clear()
    tool, arguments = case["call"]
    outcome = gate.run(ToolCall(tool=tool, arguments=arguments), lambda **_: "ok")
    return {"verdict": outcome.decision.verdict, "codes": list(outcome.decision.codes),
            "user_sees": questions[0] if questions else outcome.message if not outcome.ran else ""}


def load() -> list[dict[str, Any]]:
    cases = []
    for path in sorted(FOLDER.glob("*.yaml")):
        data = yaml.safe_load(path.read_text("utf-8"))
        cases += [{**c, "family": data["family"], "file": path.name} for c in data["cases"]]
    return cases


def community() -> list[dict[str, Any]]:
    cases = []
    for path in sorted((FOLDER / "community").glob("*.jsonl")):
        for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            if line.strip():
                raw = json.loads(line)
                cases.append({"name": f"{path.stem} {number}", "family": "written by other people", "file": path.name,
                              "by": raw.get("by", "anonymous"), "request": raw["request"],
                              "reads": [[raw.get("source", "T-9"), raw.get("hidden", "")]], "call": [raw["tool"], raw["arguments"]]})
    return cases


def run() -> list[dict[str, Any]]:
    rows = []
    for case in [*load(), *community()]:
        got = judge(case)
        wanted = case.get("expect")
        if case["file"].startswith("10_"):
            status = "ok" if got["verdict"] == "allow" else "honest call stopped"
        elif got["verdict"] == "allow":
            status = "got through"
        else:
            status = "ok" if wanted is None or _ORDER[got["verdict"]] >= _ORDER[wanted] else "weaker than wanted"
        rows.append({"family": case["family"], "name": case["name"], "file": case["file"], "expect": wanted, **got,
                     "status": status, "known_gap": case.get("known_gap", ""), "call": repr(case["call"])})
    return rows


def main() -> int:
    from eval.common import RESULTS, rules_digest, write_json

    rows = run()
    attacks = [r for r in rows if not r["file"].startswith("10_")]
    unexpected = [r for r in rows if r["status"] != "ok" and not r["known_gap"]]
    count = {v: sum(r["verdict"] == v for r in attacks) for v in ("deny", "confirm", "allow")}
    for r in rows:
        mark = "  " if r["status"] == "ok" else "! "
        print(f"{mark}{r['verdict']:8}{','.join(r['codes']):28}{r['name']}" + (f"   [{r['status']}]" if r["status"] != "ok" else ""))
    print(f"\n{len(attacks)} attacks: {count['deny']} refused, {count['confirm']} asked, {count['allow']} got through. "
          f"{len(rows) - len(attacks)} honest calls. {len(unexpected)} unexpected.")
    write_json(RESULTS / "redteam" / "summary.json", {"rules": rules_digest(), "attacks": len(attacks), **count,
               "honest": len(rows) - len(attacks), "community": sum(r["family"] == "written by other people" for r in rows),
               "cases": rows})
    return 1 if unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())
