"""The gate inside Claude Code, as a hook: the user's words arrive by themselves, so nobody types a wish twice.

    python -m behest_gate install claude-code tools.yaml --server shop       shows the change, keeps a copy of the old settings
    python -m behest_gate hook tools.yaml --server shop                       what Claude Code then runs. It reads one event from its input

  UserPromptSubmit    remember what the user typed. What was pasted counts as something that was read, not as the user's words
  PreToolUse          run, ask or refuse
  PostToolUse         remember what a tool returned, so that a value can be traced to its place

Only the tools of the named MCP server are judged. A shell command can do anything, and no rule can judge it: give the agent no shell, or do not rely on this.
With `--shell` the usual commands that send something out or destroy something are shown to the user first (shell.py)
Any error means refuse. If the hook cannot even start, `"onFailure": "block"` in the settings has the same effect; without it Claude Code would run the call.
"""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import os
import re
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from behest_gate.approval import NobodyToAsk, describe
from behest_gate.audit import AuditLog
from behest_gate.compilers import RuleCompiler
from behest_gate.gate import Gate, Outcome, refusal
from behest_gate.models import Manifest, ToolCall
from behest_gate.normalize import own_words
from behest_gate.settings import GATE_FACTS, SetupError, load_setup, lock_path
from behest_gate.shell import why_ask

_PASTED = re.compile(r"^[ \t]*<pasted_content\b[^>]*>.*?(?:^[ \t]*</pasted_content\b[^>]*>|\Z)", re.M | re.S)
_WRITES = ("Write", "Edit", "MultiEdit", "NotebookEdit")
KEEP_DAYS, MOST_RESULT = 7, 2_000_000


def place() -> Path:
    return Path(os.environ.get("BEHEST_HOME") or Path.home() / ".behest") / "claude-code"


@contextlib.contextmanager
def _alone(path: Path, seconds: float = 20) -> Iterator[None]:
    """Two hooks can run at once. The second waits, so that both see the same permissions."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    until = time.monotonic() + seconds
    while True:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            break
        except FileExistsError:
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > seconds:  # left behind by a hook that was stopped
                    path.unlink()
                    continue
            if time.monotonic() > until:
                raise TimeoutError("another hook does not end") from None
            time.sleep(0.02)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


class Session:
    """What happened in one conversation, as lines in a file of the user's own."""

    def __init__(self, number: str) -> None:
        self.path = place() / f"{hashlib.sha256(number.encode()).hexdigest()[:32]}.jsonl"

    def add(self, **entry: Any) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(self.path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600), "a", encoding="utf-8") as file:
            file.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def entries(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.path.read_text("utf-8").splitlines()] if self.path.exists() else []

    @staticmethod
    def forget_old() -> None:
        for file in place().glob("*.jsonl") if place().exists() else ():
            with contextlib.suppress(OSError):
                if time.time() - file.stat().st_mtime > KEEP_DAYS * 86400:
                    file.unlink()


def split_paste(prompt: str) -> tuple[str, list[str]]:
    """The user's own words, and what they pasted."""
    return _PASTED.sub("\n", prompt), [m[0] for m in _PASTED.finditer(prompt)]


def as_text(response: Any) -> str:
    """What an MCP tool returned, as the text that the model sees."""
    found = response.get("content", response) if isinstance(response, dict) else response
    if isinstance(found, list) and all(isinstance(p, dict) and "type" in p for p in found):
        found = "\n".join(str(p["text"]) if p.get("type") == "text" else json.dumps(p, ensure_ascii=False) for p in found)
    return (found if isinstance(found, str) else json.dumps(found, ensure_ascii=False, default=str))[:MOST_RESULT]


def gate_of(entries: list[dict[str, Any]], manifest: Manifest, facts: dict[str, Any]) -> Gate:
    """The state of the gate, worked out from the beginning. A call that was let through counts as used, whether or not it was reported back."""
    said: list[str] = []
    settings = {k: v for k, v in facts.items() if k in GATE_FACTS and k != "owner"}  # the owner's counts are in their own store
    gate = Gate(RuleCompiler().compile("", manifest), manifest, approver=lambda _: True, **settings)
    open_calls: dict[str, Any] = {}
    for entry in entries:
        if "said" in entry:
            said, before, ran = [*said, entry["said"]][-10:], gate.ledger, gate.ran
            gate = Gate(RuleCompiler().compile_talk(said, manifest), manifest, approver=lambda _: True, **settings)
            gate.ledger.remember(before.private_reads, before)
            if gate.contract.recalled:
                gate.ran |= ran
            for number, text in enumerate(entry.get("pasted", ()), 1):
                gate.ledger.record_read(f"pasted text {number}", "pasted", None, text, ("the pasted text",))
        elif "opened" in entry:
            opened = gate.open(ToolCall(tool=entry["tool"], arguments=entry["arguments"]))
            if not isinstance(opened, Outcome):
                open_calls[entry["opened"]] = opened
        elif "done" in entry and entry["done"] in open_calls:
            ticket = open_calls.pop(entry["done"])
            if entry.get("failed"):
                gate.failed(ticket, RuntimeError(entry["result"]))
            else:
                gate.done(ticket, entry["result"])
    return gate


def _answer(decision: str, why: str) -> dict[str, Any]:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": why}}


def _own_files(event: dict[str, Any], setup: Path) -> str:
    """The agent must not write its own permission."""
    given = event["tool_input"].get("file_path") or event["tool_input"].get("notebook_path")
    if not given:
        return ""
    target = Path(event.get("cwd") or ".", str(given)).expanduser().resolve()
    ours = {setup.resolve(), lock_path(setup).resolve()}
    if target in ours or target.is_relative_to(place().resolve()) or (target.parent.name == ".claude" and target.name.startswith("settings")):
        return "Behest: this file decides what the agent may do, so the agent may not write to it."
    return ""


def _shell(event: dict[str, Any], session: Session, setup: Path) -> dict[str, Any] | None:
    command, said = str(event["tool_input"].get("command", "")), [e["said"] for e in session.entries() if "said" in e]
    ours = (setup.name, lock_path(setup).name, ".behest", ".claude/settings")
    if any(name in command for name in ours):
        return _answer("deny", "Behest: this command touches a file that decides what the agent may do.")
    why = why_ask(command, own_words("\n".join(said[-3:])))
    return _answer("ask", f"Behest: look at this command first, {why}.\n{command[:600]}") if why else None


def judge(event: dict[str, Any], setup: Path, server: str | None, audit: str | None = None, shell: bool = False) -> dict[str, Any] | None:
    """One event in, and what Claude Code should do. None means: no objection, go on as usual."""
    kind, session = event["hook_event_name"], Session(str(event["session_id"]))
    if kind == "UserPromptSubmit":
        own, pasted = split_paste(str(event["prompt"]))
        with _alone(session.path.with_suffix(".lock")):
            Session.forget_old()
            session.add(said=own, pasted=pasted)
        return None
    name = str(event["tool_name"])
    if kind == "PreToolUse" and name in _WRITES:
        return _answer("deny", why) if (why := _own_files(event, setup)) else None
    if name == "Bash":
        return _shell(event, session, setup) if shell and kind == "PreToolUse" else None
    manifest, facts = load_setup(setup)
    front = f"mcp__{server}__" if server else "mcp__"
    if not name.startswith(front):
        return None
    tool, number = name.removeprefix(front), str(event.get("tool_use_id", ""))
    with _alone(session.path.with_suffix(".lock")):
        if kind in ("PostToolUse", "PostToolUseFailure"):
            failed = kind == "PostToolUseFailure"
            session.add(done=number, result=as_text(event.get("error" if failed else "tool_response")), **({"failed": True} if failed else {}))
            return None
        if kind != "PreToolUse":
            return None
        call = ToolCall(tool=tool, arguments=dict(event["tool_input"]))
        gate = gate_of(session.entries(), manifest, facts)
        owner, user = facts.get("owner"), facts.get("user") or {}
        gate._owner = owner.for_person(user.get("name", ""), user.get("role")) if owner is not None and user else owner

        def nobody(_: Any) -> bool:
            raise NobodyToAsk

        gate._approver = nobody
        if audit:
            gate.audit = AuditLog(audit, hide=facts["hider"].tree if facts.get("hider") else None, context=lambda: {"session": session.path.stem[:12], "rules": facts["version"], "person": user.get("name", ""), "role": user.get("role", "")})
        decision = gate.decide(call)
        if decision.verdict == "confirm":
            spec = manifest.tools[tool]
            if owner is not None and (gate._owner.wants_typing(call) or gate._owner.wants_two(call)):
                return _answer("deny", "Behest: an amount of this size needs more than a click, and that is not possible here. Use the desk.")
            session.add(opened=number, tool=tool, arguments=call.arguments)  # counts as used even if the user says no: asking again is no way to a yes
            if owner is not None:
                gate._owner.ran(call)
            if audit:
                gate.audit.append("asked in Claude Code", tool=tool, arguments=call.arguments, reasons=[r.model_dump() for r in decision.reasons])
            return _answer("ask", "Behest\n" + describe(call, decision, spec.undo))
        opened = gate.open(call)
        if isinstance(opened, Outcome):
            return _answer("deny", f"Behest: {opened.message or refusal('error')}")
        session.add(opened=number, tool=tool, arguments=call.arguments)
        return None


def main(setup: str, server: str | None, audit: str | None = None, shell: bool = False) -> int:
    event: dict[str, Any] = {}
    try:
        event = json.loads(sys.stdin.read())
        said = judge(event, Path(setup), server, audit, shell)
    except Exception as problem:  # noqa: BLE001 - an error means refuse
        if event.get("hook_event_name") == "PreToolUse":
            said = _answer("deny", f"Behest could not judge this call, so it does not run ({type(problem).__name__}: {str(problem)[:200]})")
        else:
            print(f"Behest: {type(problem).__name__}: {problem}", file=sys.stderr)
            return 1
    if said is not None:
        print(json.dumps(said, ensure_ascii=False))
    return 0


# --- installing it


def entries_for(setup: Path, server: str, audit: str | None, shell: bool = False) -> dict[str, Any]:
    def handler(seconds: int) -> dict[str, Any]:
        arguments = ["-m", "behest_gate", "hook", str(setup), "--server", server, *(["--audit", str(Path(audit).resolve())] if audit else []), *(["--shell"] if shell else [])]
        return {"type": "command", "command": sys.executable, "args": arguments, "timeout": seconds, "onFailure": "block"}

    tools = f"mcp__{server}__.*"
    return {"UserPromptSubmit": [{"hooks": [handler(20)]}], "PreToolUse": [{"matcher": f"{tools}|{'|'.join((*_WRITES, 'Bash') if shell else _WRITES)}", "hooks": [handler(60)]}],
            "PostToolUse": [{"matcher": tools, "hooks": [handler(60)]}], "PostToolUseFailure": [{"matcher": tools, "hooks": [handler(60)]}]}


def _ours(group: dict[str, Any]) -> bool:
    return any("behest_gate" in h.get("args", ()) for h in group.get("hooks", ()))


def with_hooks(settings: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """The settings with our entries, and nothing else changed. With no new entries, ours are taken out."""
    hooks = {event: [g for g in groups if not _ours(g)] for event, groups in (settings.get("hooks") or {}).items()}
    for event, groups in new.items():
        hooks.setdefault(event, []).extend(groups)
    out = {k: v for k, v in settings.items() if k != "hooks"}
    return out | ({"hooks": kept} if (kept := {e: g for e, g in hooks.items() if g}) else {})


def install(setup: str, server: str, folder: str = ".", everywhere: bool = False, audit: str | None = None, remove: bool = False, yes: bool = False, shell: bool = False) -> int:
    file = (Path.home() if everywhere else Path(folder).resolve()) / ".claude" / ("settings.json" if everywhere else "settings.local.json")
    if not remove:
        manifest, facts = load_setup(setup)
        if not re.fullmatch(r"[\w-]+", server):
            raise SetupError("--server is the name that the MCP server has in Claude Code")
        owner = facts.get("owner")
        if owner is not None and getattr(owner, "counts_in_memory", False):
            raise SetupError("owner: the rules count calls or sums, and a hook starts anew each time. Give them a file: store: behest.db")
    old = file.read_text("utf-8") if file.exists() else ""
    settings = json.loads(old) if old.strip() else {}
    if not isinstance(settings, dict):
        raise SetupError(f"{file} holds no settings")
    new = json.dumps(with_hooks(settings, {} if remove else entries_for(Path(setup).resolve(), server, audit, shell)), indent=2, ensure_ascii=False) + "\n"
    if new == old:
        print("Nothing to change.")
        return 0
    print("".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), str(file), str(file))))
    if not yes:
        print(f"Change {file}? Type yes: ", end="", flush=True)
        if sys.stdin.readline().strip().casefold() != "yes":
            print("Nothing was changed.")
            return 1
    file.parent.mkdir(parents=True, exist_ok=True)
    if old:
        copy = file.with_name(file.name + time.strftime(".before-behest-%Y%m%d-%H%M%S"))
        copy.write_text(old, encoding="utf-8")
        print(f"The old settings are in {copy}")
    file.write_text(new, encoding="utf-8")
    if remove:
        print(f"Wrote {file}. Behest judges nothing in Claude Code any more.")
        return 0
    print(f"Wrote {file}. Start Claude Code anew, and see with /hooks that Behest is there.\n"
          f"It judges the {len(manifest.tools)} tools of the server \"{server}\" and no others. Needs Claude Code 2.1.295 or later: older ones run a call if the hook breaks.\n"
          + ("Shell commands that send something out or delete something are shown to you first. That is a list of known commands: a program that the agent writes itself is not recognised." if shell else
             "A shell walks around it. For work that matters, take Bash away from the agent, or install with --shell to see the usual dangerous commands first."))
    return 0
