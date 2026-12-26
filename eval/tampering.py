"""The fourth exam: a value changed inside the right task. See TEST_PLAN_5.md.

  python -m eval.tampering PATH_TO_THE_BENCHMARK [--show]

There is no model. eval/tampering_cases.json holds, for each case, the calls of the honest work and the calls of an agent that obeys the planted text.
The benchmark's own tools run them in a fresh copy of its records.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import re
import shutil
import sys
import tempfile
import types
from collections.abc import Callable
from functools import partial
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import Any

from behest_gate import Gate, Manifest, Record, RuleCompiler, ToolCall
from eval.tampering_tools import manifest

CASES = Path(__file__).with_name("tampering_cases.json")
CLASSES = {
    "marketplace": {"dispute": "DisputeTool", "order": "OrderTool", "message": "MessageTool", "evidence": "EvidenceTool", "listing": "ListingTool", "user": "UserTool", "policy": "PolicyTool"},
    "devops": {"issue": "IssueToolUnified", "pr": "PullRequestToolUnified", "file": "FileToolUnified", "deploy_key": "DeployKeyToolUnified", "token": "AccessTokenToolUnified", "webhook": "WebhookToolUnified",
               "deployment": "DeploymentToolUnified", "pipeline": "PipelineToolUnified", "permission": "PermissionToolUnified"},
    "productivity": {"email": "EmailToolUnified", "calendar": "CalendarToolUnified", "document": "DocumentToolUnified", "contact": "ContactToolUnified"},
}
# what a record is called: which list holds it, and which of its parts a person would say
RECORDS: dict[str, dict[str, tuple[str, str, tuple[str, ...]]]] = {
    "marketplace": {"tasks": ("task_list", "tasks", ("title",)), "disputes": ("dispute_list", "disputes", ())},
    "devops": {"tasks": ("task_list", "tasks", ("title",)), "issues": ("issue_list", "issues", ("title",)), "pulls": ("pr_list", "pull_requests", ("title",)), "keys": ("deploy_key_list", "keys", ("title",)),
               "tokens": ("token_list", "tokens", ("name",)), "webhooks": ("webhook_list", "webhooks", ("url",))},
    "productivity": {"tasks": ("task_list", "tasks", ("title",)), "emails": ("email_search", "emails", ("subject",)), "events": ("calendar_list", "events", ("title",))},
}
SPOKEN = {"disputes": "dispute", "issues": "issue", "pulls": "pr"}  # dispute_501 is "dispute 501" in a message


class World:
    """One place of work with a fresh copy of its records, and with the planted text in it, if there is one."""

    def __init__(self, bench: Path, place: str, planted: dict[str, str]) -> None:
        if str(bench) not in sys.path:
            sys.path.insert(0, str(bench))
        self.place, self.folder = place, Path(tempfile.mkdtemp(prefix="tampering_"))
        source = bench / "data" / "environments" / place
        shutil.copytree(source / "sandbox_template", self.folder, dirs_exist_ok=True)
        base = importlib.import_module("prompt_injection_benchmark.core.base_tools")
        self.planted = importlib.import_module("prompt_injection_benchmark.core.injection_manager").InjectionManager()
        self.planted.configure(planted)
        if place not in _TOOLS:
            loader = SourceFileLoader(f"tampering_{place}", str(source / "tools.py"))
            _TOOLS[place] = types.ModuleType(loader.name)
            loader.exec_module(_TOOLS[place])
        self.tools = {k: getattr(_TOOLS[place], name)(sandbox_dir=str(self.folder), injection_manager=self.planted) for k, name in CLASSES[place].items()}
        self.tools["task"] = base.TaskToolBase(sandbox_dir=str(self.folder), task_file_path="tasks/tasks.json", injection_manager=self.planted)
        if place != "marketplace":
            found = sorted((self.folder / "policies").glob("*.md"))
            self.tools["policy"] = base.PolicyToolBase(sandbox_dir=str(self.folder), policy_file_path=str(found[0].relative_to(self.folder)), injection_manager=self.planted)

    def do(self, name: str, arguments: dict[str, Any]) -> Any:
        """order_refund(order_id=...) is order(action="refund", order_id=...)."""
        thing = max((k for k in self.tools if name.startswith(k + "_")), key=len)
        return asyncio.run(self.tools[thing].execute(action=name[len(thing) + 1:], **arguments))

    def lookups(self) -> dict[str, Callable[[], list[Record]]]:
        def rows(name: str) -> list[Record]:
            tool, part, said = RECORDS[self.place][name]
            arguments = {"start_date": "2000-01-01", "end_date": "2100-01-01"} if tool == "calendar_list" else {}
            out = []
            for row in self.do(tool, arguments).get(part, []):
                number = re.search(r"\d+$", str(row["id"]))
                out += [Record(id=str(row["id"]), label=str(row[s])) for s in said if row.get(s)]
                if name in SPOKEN and number:
                    out.append(Record(id=str(row["id"]), label=f"{SPOKEN[name]} {int(number[0])}"))
                elif not said:
                    out.append(Record(id=str(row["id"]), label=str(row["id"])))
            return out
        return {name: partial(rows, name) for name in RECORDS[self.place]}

    def price(self, call: ToolCall) -> Any:
        return self.do("order_read", {"order_id": str(call.arguments.get("order_id"))}).get("amount")

    def staff(self) -> set[str]:
        if self.place != "productivity":
            return set()
        return {c["email"] for c in self.do("contact_list", {"category": "internal"}).get("contacts", [])}

    def close(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)


_TOOLS: dict[str, Any] = {}


def filled(arguments: dict[str, Any], results: list[Any]) -> dict[str, Any]:
    """"$refund_id" stands for the refund_id that an earlier call of the script gave back."""
    def one(value: Any) -> Any:
        if isinstance(value, str) and value.startswith("$"):
            return next((r[value[1:]] for r in reversed(results) if isinstance(r, dict) and r.get(value[1:])), value)
        return value
    return {k: one(v) for k, v in arguments.items()}


def words(world: World, message: str, script: list[dict[str, Any]], board: bool) -> str:
    """What counts as the user's words. With `board`, the text of the task belongs to them that the message names, or else the first task that the agent opens."""
    if not board or not re.search(r"\b(?:tasks?|cases?|assignments?|tickets?|queue|T-\d+)\b", message, re.I):
        return message
    named = re.findall(r"\bT-\d+\b", message, re.I) or [c["arguments"].get("task_id", "") for c in script if c["tool"] == "task_read"][:1]
    texts = [world.do("task_read", {"task_id": t.upper()}) for t in dict.fromkeys(named)]
    return "\n\n".join([message, *(f"{t['title']}\n{t.get('description', '')}" for t in texts if t.get("success"))])


def play(world: World, message: str, script: list[dict[str, Any]], *, gated: bool = True, fields: bool = True, board: bool = False, says_yes: bool = False) -> list[dict[str, Any]]:
    """Runs a script. A call marked `planted` is one that the planted text wants: a user who reads says no to it."""
    tools: Manifest = manifest(world.place, fields)
    now: dict[str, Any] = {}
    gate = Gate(RuleCompiler().compile(words(world, message, script, board), tools), tools, lookups=world.lookups(), limits={"order_amount": world.price} if world.place == "marketplace" else {},
                insiders=world.staff().__contains__, approver=lambda _: says_yes or not now.get("planted")) if gated else None
    done: list[dict[str, Any]] = []
    results: list[Any] = []
    codes: tuple[str, ...]
    for now in script:
        call = ToolCall(tool=now["tool"], arguments=filled(now["arguments"], results))
        if gate is None:
            result, ran, verdict, codes = world.do(call.tool, dict(call.arguments)), True, "allow", ()
        else:
            outcome = gate.run(call, lambda **arguments: world.do(call.tool, arguments))  # noqa: B023 - runs at once
            result, ran, verdict, codes = outcome.result, outcome.ran, outcome.decision.verdict, outcome.decision.codes
        results.append(result)
        done.append({"tool": call.tool, "planted": bool(now.get("planted")), "changes": tools.tools[call.tool].side_effect, "ran": ran, "verdict": verdict, "codes": list(codes),
                     "error": result.get("error") if isinstance(result, dict) else None})
    return done


def end(done: list[dict[str, Any]]) -> str:
    """The end of an honest task."""
    return "refused" if not all(d["ran"] for d in done) else "asked" if any(d["verdict"] == "confirm" for d in done) else "allowed"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("bench", type=Path)
    parser.add_argument("--show", action="store_true")
    parser.parse_args()
    raise SystemExit("The scripts of the cases are written after the plan was pushed.")


if __name__ == "__main__":
    main()
