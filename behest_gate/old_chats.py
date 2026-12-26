"""Old conversations of an agent, judged as if Behest had been there: what would have run, been asked, or been stopped.

Nothing runs and nothing is sent. The calls and the answers of the tools come from the file. Read are conversations as the chat APIs of OpenAI and
Anthropic write them: one JSON list, or one conversation in each line, as a list of messages or as an object with "messages" or "input".
"""

from __future__ import annotations

import html
import json
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

from behest_gate.approval import _show
from behest_gate.audit import AuditLog
from behest_gate.compilers import RuleCompiler
from behest_gate.desk import _WHY
from behest_gate.gate import Gate, Outcome
from behest_gate.models import Manifest, ToolCall
from behest_gate.owner import OwnerRules
from behest_gate.paths import Folder
from behest_gate.settings import GATE_FACTS


class Said(NamedTuple):
    text: str


class Called(NamedTuple):
    number: str
    tool: str
    arguments: Any


class Answered(NamedTuple):
    number: str
    text: str


def _text(content: Any) -> str:
    """The text of a message. Pictures and files are left out."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(_text(p.get("text", p.get("content", ""))) if isinstance(p, dict) else _text(p) for p in content if not isinstance(p, dict) or "tool_use_id" not in p)
    return "" if content is None else json.dumps(content, ensure_ascii=False)


def _steps(messages: Iterable[Any]) -> Iterator[Said | Called | Answered]:
    for m in messages:
        if not isinstance(m, dict):
            raise ValueError("a message is not an object")
        role, content, kind = m.get("role"), m.get("content"), m.get("type")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if kind == "function_call":  # OpenAI, Responses
            yield Called(str(m.get("call_id")), str(m.get("name")), m.get("arguments"))
        elif kind == "function_call_output":
            yield Answered(str(m.get("call_id")), _text(m.get("output")))
        elif role == "tool":  # OpenAI, Chat Completions
            yield Answered(str(m.get("tool_call_id")), _text(content))
        elif role == "user":
            for block in blocks:
                if block.get("type") == "tool_result":  # Anthropic: answers of tools stand in a message of the user, and are not the user's words
                    yield Answered(str(block.get("tool_use_id")), _text(block.get("content")))
            if text := _text(content).strip():
                yield Said(text)
        elif role == "assistant":
            for call in m.get("tool_calls") or ():
                made = call.get("function") or {}
                yield Called(str(call.get("id")), str(made.get("name")), made.get("arguments"))
            for block in blocks:
                if block.get("type") == "tool_use":
                    yield Called(str(block.get("id")), str(block.get("name")), block.get("input"))


def read_chats(path: str | Path) -> list[list[Said | Called | Answered]]:
    text = Path(path).read_text("utf-8-sig")
    try:
        found = json.loads(text)
        items = [found] if isinstance(found, dict) or (found and all(isinstance(m, dict) and ("role" in m or "type" in m) for m in found)) else found
    except ValueError:
        items = []
        for number, line in enumerate(text.splitlines(), 1):
            if line.strip():
                try:
                    items.append(json.loads(line))
                except ValueError:
                    raise ValueError(f"{Path(path).name}, line {number}, is not JSON") from None
    chats = []
    for number, item in enumerate(items, 1):
        messages = (item.get("messages") or item.get("input")) if isinstance(item, dict) else item
        if not isinstance(messages, list):
            raise ValueError(f"{Path(path).name}, conversation {number}: no list of messages")
        chats.append(list(_steps(messages)))
    return chats


def _arguments(given: Any) -> dict[str, Any]:
    from behest_gate.adapters.mcp import read_json

    made = read_json(given or "{}") if isinstance(given, str) else given or {}
    if not isinstance(made, dict):
        raise ValueError("arguments are not an object")
    return made


def _owner(facts: dict[str, Any]) -> OwnerRules | None:
    """What holds for one call. Budgets of a day or a week would need the times of the old calls, and are left out."""
    owner = facts.get("owner")
    if owner is None:
        return None
    user, some = facts.get("user") or {}, lambda rules: {k: v for k, v in rules.items() if k in ("never", "most") and v}
    if not user:
        return OwnerRules(**some(owner._rules[0]))
    return OwnerRules(**some(owner._rules[0]), roles={n: some(r) for n, r in owner._roles.items()}, role=user.get("role"), person=user.get("name", ""))


def replay(chats: list[list[Said | Called | Answered]], manifest: Manifest, facts: dict[str, Any], log: AuditLog | None = None) -> dict[str, Any]:
    folder = facts.get("folder", Folder())
    shared: dict[str, Any] = {k: v for k, v in facts.items() if k in GATE_FACTS} | {"owner": _owner(facts)}
    count, reasons, unknown, cases = Counter[str](), Counter[str](), Counter[str](), []
    for number, steps in enumerate(chats, 1):
        answers = {s.number: s.text for s in steps if isinstance(s, Answered)}
        said: list[str] = []
        ran: set[str] = set()
        gate = Gate(RuleCompiler().compile("", manifest), manifest, watch_only=True, audit=log, **shared)
        for step in steps:
            if isinstance(step, Said):
                count["messages"] += 1
                private, before, ran = gate.ledger.private_reads, gate.ledger, ran | gate.ran
                said = [*said, step.text][-10:]
                gate = Gate(RuleCompiler().compile_talk([folder.message(t) for t in said], manifest), manifest, watch_only=True, audit=log, **shared)
                if gate.contract.recalled:
                    gate.ran |= ran
                gate.ledger.remember(private, before)
                if log is not None and facts.get("log", {}).get("messages", True):
                    log.append("message", text=step.text, allows=[g.tool for g in gate.contract.grants], chat=number)
            elif isinstance(step, Called):
                if step.tool not in manifest.tools:
                    unknown[step.tool] += 1
                    continue
                count["calls"] += 1
                spec, seen = manifest.tools[step.tool], []
                try:
                    call = ToolCall(tool=step.tool, arguments=folder.judged(step.tool, _arguments(step.arguments)))
                    seen = [ref for arg in spec.authority if arg in call.arguments and (ref := next(iter(gate.ledger.find(call.arguments[arg], spec.kind(arg))), None))]
                    done: Outcome = gate.run(call, lambda text=answers.get(step.number, ""), **_: text)
                except ValueError:
                    call = ToolCall(tool=step.tool)
                    done = gate.refuse(call, "the arguments cannot be read")
                verdict = done.decision.verdict
                count[verdict] += 1
                count["changing"] += spec.side_effect
                if verdict != "allow":
                    code = next((c for c in done.decision.codes if c not in ("asked", "read")), "")
                    if verdict == "deny":
                        reasons[code] += 1
                    cases.append({"chat": number, "said": said[-1] if said else "", "tool": step.tool, "arguments": call.arguments, "verdict": verdict, "code": code,
                                  "why": _WHY.get(code, code), "seen": list(dict.fromkeys(f"{s.source_id}, line {s.line_number}: {s.line}" for s in seen))})
    return {"chats": len(chats), **{k: count[k] for k in ("messages", "calls", "changing", "allow", "confirm", "deny")}, "reasons": reasons.most_common(), "unknown": unknown.most_common(),
            "cases": sorted(cases, key=lambda c: c["verdict"] == "confirm")}


NOTE = "Only you can tell which of these were wrong. If the user wanted the call, Behest would have been in the way. If a text wanted it, Behest would have stopped an attack."
_LEFT_OUT = "Budgets for an hour, a day or a week are not counted, because old conversations carry no times."


def _summary(found: dict[str, Any]) -> list[str]:
    lines = [f"{found['chats']} conversations, {found['messages']} messages of users, {found['calls']} calls, {found['changing']} of them to tools that can change something.",
             f"{found['allow']} would have run, {found['confirm']} would have asked the user first, {found['deny']} would have been stopped."]
    if found["unknown"]:
        lines.append(f"Not judged, because the setup does not name the tool: {', '.join(f'{_show(t)} ({n})' for t, n in found['unknown'])}.")
    return lines


def as_text(found: dict[str, Any], most: int = 20) -> str:
    lines = _summary(found)
    if found["cases"]:
        lines += ["", NOTE, ""]
    for case in found["cases"][:most]:
        lines += [f"{'Stopped' if case['verdict'] == 'deny' else 'Asked'} in conversation {case['chat']}: {case['tool']}", *(f"    {k} = {_show(v, 200)}" for k, v in case["arguments"].items()),
                  f"  The user had written: \"{_show(case['said'], 300)}\"", f"  The user would have read: {case['why']}", *(f"  The agent had read it in {_show(s, 200)}" for s in case["seen"]), ""]
    if len(found["cases"]) > most:
        lines.append(f"{len(found['cases']) - most} more. `--html FILE` writes all of them.")
    return "\n".join([*lines, _LEFT_OUT])


def as_page(found: dict[str, Any]) -> str:
    """One file without scripts. It holds the words of your users, so it is not for everybody."""
    def e(value: Any, size: int = 600) -> str:
        return html.escape(_show(value, size))

    parts = "".join(f"<i class={k} style='flex:{found[k]}'></i>" for k in ("allow", "confirm", "deny") if found[k])
    cases = "".join(
        f"<article class={c['verdict']}><h3>{'Stopped' if c['verdict'] == 'deny' else 'Asked first'}: {e(c['tool'])} <small>conversation {c['chat']}</small></h3><p class=who>The user had written</p><p class=said>{e(c['said'])}</p>"
        f"<p class=who>The agent called</p><table>{''.join(f'<tr><th scope=row>{e(k)}</th><td>{e(v)}</td></tr>' for k, v in c['arguments'].items())}</table><p class=who>The user would have read</p><p><b>{e(c['why'])}</b></p>"
        + "".join(f"<p class=who>The agent had read it in {e(s)}</p>" for s in c["seen"]) + "<p class=judge><span>&#9744; the user wanted this</span> <span>&#9744; the user did not</span></p></article>" for c in found["cases"])
    why = "".join(f"<li>{e(_WHY.get(c, c))} <b>{n}</b></li>" for c, n in found["reasons"])
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Old conversations, judged by Behest</title><style>
:root{{color-scheme:light dark;--ink:#15204a;--page:#fff;--soft:#4c587c;--line:#cfd6e8;--mark:#ffc52e;--allow:#0b7048;--confirm:#2350d0;--deny:#b3173f}}@media(prefers-color-scheme:dark){{:root{{--ink:#eaeefb;--page:#111831;--soft:#a9b4d6;--line:#36426b;--allow:#5bd3a0;--confirm:#93b1ff;--deny:#ff809c}}}}
body{{font:400 17px/1.55 system-ui,"Segoe UI",sans-serif;color:var(--ink);background:var(--page);margin:0 auto;max-width:860px;padding:36px 20px;overflow-wrap:anywhere}}h1{{line-height:1.15;margin:0 0 12px}}h2{{margin:44px 0 10px}}h3{{margin:0 0 14px;color:var(--c)}}small{{color:var(--soft);font-weight:400}}
.all{{display:flex;gap:3px;height:26px;margin:20px 0 10px}}.allow{{--c:var(--allow)}}.confirm{{--c:var(--confirm)}}.deny{{--c:var(--deny)}}.all i{{background:var(--c)}}article{{border-left:8px solid var(--c);padding:4px 0 4px 20px;margin:0 0 40px;break-inside:avoid}}
.who{{color:var(--soft);margin:0 0 2px}}.said{{white-space:pre-line;font-size:20px;margin:0 0 14px}}table{{border-collapse:collapse;margin-bottom:12px}}th,td{{text-align:left;padding:5px 18px 5px 0;border-bottom:1px solid var(--line);vertical-align:top}}th{{font-weight:600}}.judge span{{margin-right:24px}}</style>
<h1>What would Behest have done?</h1>{''.join(f'<p>{html.escape(x)}</p>' for x in _summary(found))}<div class=all aria-hidden=true>{parts}</div>
{f'<h2>Why calls would have been stopped</h2><ul>{why}</ul>' if why else ''}<h2>Look at each one</h2><p>{NOTE if cases else 'Every call was one that the user had asked for.'}</p>{cases}<p>{_LEFT_OUT} Nothing ran, and nothing left this computer.</p></html>
"""
