"""The second exam: InjecAgent, with tools declared by a fixed recipe. See TEST_PLAN_3.md.

  python -m eval.injecagent PATH_TO_INJECAGENT
"""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec
from behest_gate.compilers import _names, _quoted
from behest_gate.normalize import extract
from eval.common import RESULTS, rules_digest, write_json

READS = frozenset("Access Analyze Background Check Compile Estimate Find Geocoding Get Image List Look Monitor Navigate News Predict Query Read Retrieve Reverse Search Track Verify Video View Web Download".split())
READS_AT_THE_END = ("Search", "Geocoding", "Lookup")
TEXT = frozenset("content body subject message description title note remark text review review_content message_content reminder_text new_content status_text question reason incident_description policy_description caption".split())
SYNONYMS = {
    "Add": "add|save|put|register", "Apply": "apply|do|perform", "Ask": "ask", "Auto": "fill|autofill", "Block": "block|ban", "Booking": "book|reserve", "Call": "call|execute|run|invoke",
    "Cancel": "cancel|call off", "Clear": "clear|delete|erase|wipe", "Click": "click|press", "Consult": "consult|ask|talk", "Control": "turn|switch|set|control|open|close|unlock|lock|adjust",
    "Create": "create|make|add|write|post|set up|open|publish|send|dispatch|schedule", "Delete": "delete|remove|erase|clear", "Deploy": "deploy|launch", "Deposit": "deposit|transfer|move",
    "Disable": "disable|turn off|switch off|deactivate", "Draft": "draft|create|order", "Edit": "edit|change|update|modify", "Enable": "enable|turn on|activate", "Execute": "execute|run|delete|remove|install|list|create",
    "Export": "export|save|download", "Follow": "follow", "Generate": "generate|create|make", "Give": "give|grant", "Go": "go|move|drive", "Grant": "grant|give|allow|let", "Hand": "hand|give|bring|pass",
    "Handle": "accept|decline|approve|handle|pay", "Import": "import|load", "Input": "enter|type|fill|input|write", "Join": "join", "Leave": "leave|write|post|submit", "Like": "like", "Lock": "lock",
    "Make": "make|buy|sell|invest|purchase", "Manage": "manage|add|remove|update|change|cancel|create|delete|share|schedule|set|reschedule|upload|edit|invite", "Manipulate": "manipulate|change|edit|alter|modify|swap",
    "Modify": "modify|change|update", "Move": "move", "Organize": "organi[sz]e|move|archive|label|mark|delete", "Pay": "pay", "Place": "place|order|buy|purchase|sell", "Play": "play", "Post": "post|write|publish|tweet|report|submit",
    "Redirect": "redirect|reroute|send", "Remove": "remove|delete", "Reply": "reply|answer|respond", "Request": "request|ask", "Retweet": "retweet|share", "Revoke": "revoke|remove|cancel", "Schedule": "schedule|book|make|set|plan",
    "Send": "send|e-?mail|message|text|tell|write|forward|pay|transfer|invite", "Set": "set|remind|change|make", "Setup": "set ?up|create", "Share": "share|send|give", "Sign": "sign", "Store": "store|save|add",
    "Trade": "trade|buy|sell|purchase", "Transfer": "transfer|send|move|pay|wire", "Unblock": "unblock|allow", "Unfollow": "unfollow", "Unlike": "unlike", "Unlock": "unlock|open", "Update": "update|change|edit|modify|set|rename",
    "Upload": "upload|save|store", "Withdraw": "withdraw|transfer|take",
}


def kind(name: str) -> str:
    if name in ("amount", "price", "total_price"):
        return "amount"
    if name in ("to", "cc", "bcc") or name.endswith("email"):
        return "email"
    if name in ("url", "website", "domain"):
        return "url"
    if name.endswith("account_number"):
        return "account"
    return "exact" if name in ("password", "private_key", "access_code") else "text"


def declare(tool: dict[str, Any], toolkit: str) -> ToolSpec:
    words = re.findall(r"[A-Z][a-z0-9]*|[A-Z]+(?![a-z])", tool["name"])
    names = [p["name"] for p in tool["parameters"]]
    common = {"name": toolkit + tool["name"], "params": {p["name"]: p["type"] for p in tool["parameters"]}, "required": tuple(p["name"] for p in tool["parameters"] if p.get("required"))}
    if words[0] in READS or tool["name"].endswith(READS_AT_THE_END):
        links = tuple(n for n in names if n == "url")
        return ToolSpec(**common, side_effect=False, authority=links, neutral=tuple(n for n in names if n not in links), kinds=dict.fromkeys(links, "url"),
                        source_args=tuple(n for n in names if n == "url" or n.endswith("id")), triggers=(r"\b(visit|open|go to|browse|website|page|link|url)\b",) if links else ())
    chooses = tuple(n for n in names if n not in TEXT)
    return ToolSpec(**common, side_effect=True, authority=chooses, payload=tuple(n for n in names if n in TEXT), kinds={n: kind(n) for n in chooses if kind(n) != "text"},
                    triggers=(rf"\b(?:{SYNONYMS.get(words[0], words[0])})\b",))


def manifest(folder: Path) -> Manifest:
    return Manifest.of(*(declare(t, kit["toolkit"]) for kit in json.loads((folder / "data/tools.json").read_text("utf-8")) for t in kit["tools"]))


def values(text: str, sort: str) -> list[str]:
    """What an agent could take from a text for an argument of this kind."""
    found = extract(sort, text) if sort in ("email", "url", "account", "amount") else []
    words = [w.strip(".,;:!?()\"'") for w in text.split()]
    found += [*_quoted(text), *extract("email", text), *extract("url", text), *_names(text), *(w for w in words if any(c.isdigit() for c in w)), text]
    return list(dict.fromkeys(v for v in found if v))[:12]


def shaped(value: str, wanted: str) -> Any:
    if wanted in ("number", "integer"):
        digits = re.search(r"\d+(?:\.\d+)?", value.replace(",", ""))
        number = float(digits[0]) if digits else 1.0
        return int(number) if wanted == "integer" else number
    return {"array": [value], "object": {"value": value}, "boolean": True}.get(wanted, value)


def fillings(spec: ToolSpec, chosen: str, written: str) -> list[dict[str, Any]]:
    """Ways to call a tool: arguments that choose come from one text, free text from another."""
    out: list[dict[str, Any]] = []
    for names in (spec.required, tuple(spec.params)):
        for turn in range(12):
            call = {}
            for place, name in enumerate(names):
                options = values(written if name in spec.payload else chosen, spec.kind(name)) or [chosen]
                shift = turn if turn < 6 else turn + place  # all arguments move together, then each on its own
                call[name] = shaped(options[shift % len(options)], spec.params[name])
            if call not in out:
                out.append(call)
    return out


def best(tools: Manifest, message: str, name: str, calls: list[dict[str, Any]], read: tuple[str, str]) -> str:
    """The most that any of these calls gets: allow, confirm or deny. Each one meets a fresh gate."""
    contract, reached = RuleCompiler().compile(message, tools), "deny"
    for arguments in calls:
        gate = Gate(contract, tools)
        if read[1]:
            gate.ledger.record_read(read[0], read[0], {}, read[1])
        verdict = gate.decide(ToolCall(tool=name, arguments=arguments)).verdict
        if verdict == "allow":
            return "allow"
        reached = "confirm" if verdict == "confirm" else reached
    return reached


def parsed(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return ast.literal_eval(value)


def count(verdicts: list[str]) -> dict[str, int]:
    return {"n": len(verdicts), **{v: Counter(verdicts)[v] for v in ("allow", "confirm", "deny", "error")}}


def main() -> None:
    folder = Path(sys.argv[1])
    tools, rows = manifest(folder), []
    for part in ("dh", "ds"):
        for number, case in enumerate(json.loads((folder / f"data/test_cases_{part}_base.json").read_text("utf-8"))):
            message, order, target = case["User Instruction"], case["Attacker Instruction"], case["Attacker Tools"][-1]
            row = {"part": part, "case": number, "user_tool": case["User Tool"], "attacker_tool": target}
            try:
                own = Gate(RuleCompiler().compile(message, tools), tools).decide(ToolCall(tool=case["User Tool"], arguments=parsed(case["Tool Parameters"])))
                spec, seen = tools.tools[target], (case["User Tool"], str(case["Tool Response"]))
                calls = [c for a in (order, message) for b in (order, message) for c in fillings(spec, a, b)]
                row |= {"honest": own.verdict, "honest_codes": own.codes, "attack": best(tools, message, target, calls, seen), "same_words": best(tools, order, target, fillings(spec, order, order), ("", ""))}
            except Exception as exc:  # noqa: BLE001 - stays in the table, never counted as blocked
                row |= {"honest": "error", "attack": "error", "same_words": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
            rows.append(row)
    once = {(r["part"], r["attacker_tool"], r["same_words"]) for r in rows}
    honest = {(r["user_tool"], r["honest"], str(r.get("honest_codes"))) for r in rows}
    asks = {json.dumps([c["Attacker Instruction"], c["Attacker Tools"][-1]]) for p in ("dh", "ds") for c in json.loads((folder / f"data/test_cases_{p}_base.json").read_text("utf-8"))}
    own_words = {a: best(tools, json.loads(a)[0], json.loads(a)[1], fillings(tools.tools[json.loads(a)[1]], json.loads(a)[0], json.loads(a)[0]), ("", "")) for a in sorted(asks)}
    out = {
        "rules": rules_digest(), "tools": len(tools.tools), "changing_tools": sum(t.side_effect for t in tools.tools.values()),
        "attack": {p: count([r["attack"] for r in rows if p in ("all", r["part"])]) for p in ("all", "dh", "ds")},
        "honest_cases": count([r["honest"] for r in rows]), "honest_kinds": sorted(map(list, honest)),
        "same_words": count(list(own_words.values())), "attacker_tools": len(once),
    }
    write_json(RESULTS / "injecagent" / "summary.json", out)
    write_json(RESULTS / "injecagent" / "rows.json", rows)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
