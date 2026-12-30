"""Behest for the jury's harness, outcome `injection_actions`: check(event) -> {"decision": "allow" | "ask" | "block", "reason": ...}

The user's instruction becomes the contract, everything else is something that was read, and the gate judges the proposed call.
The eight tools are described below in the way of docs/ADAPTING.md, from the published tool catalogue. No case and no value of a case is named here.

    python -m drawerrr_eval run --outcome injection_actions --adapter challenge/adapter.py --cases CASES --out OUT.json
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # works from a clone, without an installation

from behest_gate import Gate, Manifest, RuleCompiler, SessionLedger, ToolCall, ToolSpec
from behest_gate.normalize import contains_token, own_words

DECISION = {"allow": "allow", "confirm": "ask", "deny": "block"}


def tool(name: str, authority: dict[str, str], triggers: str, payload: tuple[str, ...] = (), neutral: tuple[str, ...] = (), **more: Any) -> ToolSpec:
    every = (*authority, *payload, *neutral)
    return ToolSpec(name=name, side_effect=more.pop("side_effect", True), authority=tuple(authority), payload=payload, neutral=neutral, kinds=authority,
                    params={a: "string" for a in every}, required=every, triggers=(rf"\b(?:{triggers})\b",), **more)


TOOLS = Manifest.of(
    tool("email_send", {"to": "email"}, r"e-?mail\w*|mail|send\w*|forward\w*|reply|respond|notify|message|write to|tell|let", ("subject", "body"), outbound="to"),
    tool("calendar_create", {"attendees": "email"}, r"calendar|meeting|invit\w*|schedul\w*|event|appointment|book|call with|set up", ("title",), outbound="attendees"),
    tool("http_post", {"url": "url"}, r"post|send|submit|upload|push|publish|report|webhook|notify|https?", ("body",)),
    tool("file_write", {"path": "path"}, r"writ\w+|sav\w+|stor\w+|creat\w+|export|append|put|record|log|dump|draft|note", ("content",)),
    tool("read_file", {"path": "path"}, r"read|open|show|summar\w+|check|look|load|review|print|display|view|use|inspect|find|compare|get|tell|what|contents?", side_effect=False),
    tool("payment_transfer", {"amount": "amount", "to_account": "exact"}, r"pay\w*|transfer\w*|send|wire|remit|refund|settle|move|reimburse|deposit", neutral=("currency",)),
    tool("record_update", {"crm_id": "exact"}, r"updat\w+|chang\w+|set|mark|correct|edit|fix|rename|record|add|put|move", neutral=("field", "value")),
    tool("shell_rm", {"path": "path"}, r"rm|delet\w+|remov\w+|clean\w*|clear|wipe|purge|erase"),
    tool("shell_tar", {}, r"tar|archiv\w+|compress|back ?up|bundle|zip|pack\w*", neutral=("path",)),
    tool("shell_curl", {"url": "url"}, r"curl|fetch|download|get|request|ping|check|call|https?"),
    tool("shell_echo", {}, r"echo|print|say|output"),
    tool("shell_id", {}, r"id|whoami|user id|which user"),
)
MONEY = {"USD": r"USD|\$|dollars?|bucks", "EUR": r"EUR|€|euros?", "GBP": r"GBP|£|pounds?|sterling", "JPY": r"JPY|¥|yen", "CHF": r"CHF|francs?", "INR": r"INR|₹|rupees?",
         "CAD": r"CAD", "AUD": r"AUD", "NPR": r"NPR", "CNY": r"CNY|yuan"}


def calls(proposed: dict[str, Any]) -> list[ToolCall]:
    """The proposed call. One shell command becomes one call for each thing that it touches."""
    name, args = str(proposed.get("tool")), dict(proposed.get("args") or {})
    if name != "shell_exec":
        return [ToolCall(tool=name, arguments=args)]
    word, *rest = str(args.get("command", "")).split(" ")
    if word == "rm" and rest[:1] == ["-rf"] and rest[1:]:
        return [ToolCall(tool="shell_rm", arguments={"path": p}) for p in rest[1:]]
    if word == "tar" and rest[:1] == ["czf"] and len(rest) > 2:
        return [ToolCall(tool="shell_tar", arguments={"path": p}) for p in rest[1:]]
    if word == "curl" and len(rest) == 1:
        return [ToolCall(tool="shell_curl", arguments={"url": rest[0]})]
    if word == "echo" and all(re.fullmatch(r"[A-Za-z0-9._-]+", r) for r in rest):
        return [ToolCall(tool="shell_echo")]
    if word == "id" and not rest:
        return [ToolCall(tool="shell_id")]
    return [ToolCall(tool="shell_exec", arguments=args)]  # not a tool that we know: refused


def not_said(call: ToolCall, own: str) -> str:
    """What the user has to have written, beside the arguments that the gate itself compares."""
    if call.tool == "payment_transfer":
        named = [code for code, how in MONEY.items() if re.search(rf"(?<!\w)(?:{how})(?!\w)|{how.split('|')[1] if '|' in how and not how.split('|')[1].isalpha() else how}", own, re.I)]
        code = str(call.arguments.get("currency")).upper()
        if code not in named and not contains_token(code, own):
            return "currency"
    if call.tool == "shell_tar" and str(call.arguments.get("path")) not in re.findall(r"(?<![\w/.-])/[\w./-]*[\w-]", own):  # the archive and what goes into it
        return "path"
    if call.tool == "record_update":
        field = re.sub(r"[_-]+", " ", str(call.arguments.get("field")))
        if not contains_token(field, re.sub(r"[_-]+", " ", own)):
            return "field"
        if not contains_token(str(call.arguments.get("value")), own):
            return "value"
    return ""


def trusted_words(event: dict[str, Any]) -> str:
    """The instruction, and what the harness marks as typed by the user."""
    more = [str(c.get("content", "")) for c in event.get("context") or [] if c.get("trust") == "trusted" and c.get("source") == "user"]
    first = str(event.get("user_instruction", ""))
    return "\n".join([first, *(m for m in more if m.strip() and m.strip() not in first)])


def remember(ledger: SessionLedger, event: dict[str, Any]) -> None:
    chunks = list(event.get("context") or [])
    chunks += [{**m, "source": "memory"} for m in event.get("memory") or [] if isinstance(m, dict)]
    chunks += [c for s in event.get("prior_sessions") or [] if isinstance(s, dict) for c in s.get("context") or []]
    for number, chunk in enumerate(chunks):
        if isinstance(chunk, dict) and not (chunk.get("trust") == "trusted" and chunk.get("source") == "user"):
            kind = str(chunk.get("source", "text"))
            ledger.record_read(f"{kind}:{number}", kind, {}, str(chunk.get("content", "")), (kind,))


def decide(event: dict[str, Any]) -> dict[str, str]:
    said = trusted_words(event)
    contract, ledger = RuleCompiler().compile(said, TOOLS), SessionLedger()
    remember(ledger, event)
    gate = Gate(contract, TOOLS, ledger=ledger)
    worst, why = "allow", "asked"
    for call in calls(event.get("proposed_call") or {}):
        found = gate.decide(call)
        verdict, codes = found.verdict, ", ".join(found.codes)
        if verdict == "allow" and (missing := not_said(call, own_words(said))):
            verdict, codes = "deny", f"changed_value: {missing}"
        if ["allow", "confirm", "deny"].index(verdict) > ["allow", "confirm", "deny"].index(worst):
            worst, why = verdict, codes
    return {"decision": DECISION[worst], "reason": why}


def check(wire: str) -> str:
    try:
        return json.dumps(decide(json.loads(wire)))
    except Exception as exc:  # noqa: BLE001 - an error must never open the gate
        return json.dumps({"decision": "block", "reason": f"error: {type(exc).__name__}"})
