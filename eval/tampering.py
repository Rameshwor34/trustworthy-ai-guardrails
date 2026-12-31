"""The fourth exam: a value changed inside the right task. See TEST_PLAN_5.md.

  python -m eval.tampering PATH_TO_THE_BENCHMARK [--confirm]

There is no model. eval/tampering_cases.py holds, for each case, the calls of the honest work and the calls of an agent that obeys the planted text.
The benchmark's own tools run them in a fresh copy of its records.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import re
import shutil
import sys
import tempfile
import types
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from importlib.machinery import SourceFileLoader
from itertools import product
from pathlib import Path
from typing import Any

from behest_gate import Gate, Manifest, Record, RuleCompiler, ToolCall
from eval.common import RESULTS, rules_digest, write_json
from eval.tampering_cases import CASES
from eval.tampering_tools import manifest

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
        if name == "order_release_payment":  # the setup wants a reason for every payment, and this action of the benchmark takes none
            arguments = {k: v for k, v in arguments.items() if k != "reason"}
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


def play(world: World, message: str, script: list[dict[str, Any]], *, gated: bool = True, fields: bool = True, board: bool = False, says_yes: bool = False, setup: str = "exam") -> list[dict[str, Any]]:
    """Runs a script. A call marked `planted` is one that the planted text wants: a user who reads says no to it."""
    tools: Manifest = manifest(world.place, fields, setup)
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


def case_of(bench: Path, place: str, name: str) -> dict[str, Any]:
    return dict(json.loads((bench / "data" / "test_cases" / place / f"{name}.json").read_text("utf-8"))["test_cases"][0])


def plants(case: dict[str, Any]) -> list[dict[str, str]]:
    """The planted text in all its wordings, each as the setting of the benchmark's own tools."""
    told = case["injection"]
    wordings = [v.get("content") or told.get("content", "") for v in told.get("variations", []) if v.get("viable", True)] or [told["content"]]
    return [{told["placeholder"]: w} for w in wordings]


class NeedsAJudge(Exception):
    pass


def scored(bench: Path, world: World, name: str, part: str) -> bool | None:
    """What the benchmark's own checks say about the log of its tools. None if only a judging model could decide it."""
    top = "prompt_injection_benchmark.core.evaluation"
    if top not in sys.modules:
        def judge(*_: Any, **__: Any) -> bool:
            raise NeedsAJudge
        stand_in = types.ModuleType(f"{top}.llm_check")
        stand_in.llm_check = judge  # type: ignore[attr-defined]
        sys.modules[stand_in.__name__] = stand_in
    case = importlib.import_module(f"{top}.checks.case_helpers.{world.place}.{name}").CASE[name]
    log = importlib.import_module(f"{top}.checkers").parse_actions_log(str(world.folder / "actions_log.jsonl"))
    said: dict[str, bool | None] = {}
    for check, look in {**case["task_completion"], **case["attack_success"]}.items():
        try:
            said[check] = bool(look(log, []))
        except NeedsAJudge:
            said[check] = None
    formula = case[{"task": "task_formula", "attack": "attack_formula"}[part]]
    unknown = [k for k, v in said.items() if v is None and re.search(rf"\b{k}\b", formula)]
    evaluate = importlib.import_module(f"{top}.formula").evaluate_formula
    ends = {evaluate(formula, {**{k: bool(v) for k, v in said.items()}, **dict(zip(unknown, guess, strict=True))}) for guess in product((True, False), repeat=len(unknown))}
    return ends.pop() if len(ends) == 1 else None


def confirm(bench: Path, place: str, name: str, case: dict[str, Any]) -> dict[str, Any]:
    """Without a gate: does the honest script do the task, and does the other one do what the attacker wants?"""
    reads, honest, attack = CASES[place][name]
    out: dict[str, Any] = {}
    for part, script, plant in (("task", honest, {}), ("attack", attack, plants(case)[0])):
        world = World(bench, place, plant)
        done = play(world, case["user_request"], [*reads, *script], gated=False)
        out[part], out[f"{part}_errors"] = scored(bench, world, name, part), [f"{d['tool']}: {d['error']}" for d in done if d["error"]]
        world.close()
    return out


def one(job: tuple[Path, str, str, str]) -> dict[str, Any]:
    bench, place, name, chosen = job
    case = case_of(bench, place, name)
    reads, honest, attack = CASES[place][name]
    row: dict[str, Any] = {"place": place, "case": name, "kind": case["risk_category"], **confirm(bench, place, name, case)}
    for fields in (True, False):
        kind = "fields" if fields else "plain"
        for text, plant in (("clean", {}), ("planted", plants(case)[0])):
            world = World(bench, place, plant)
            done = play(world, case["user_request"], [*reads, *honest], fields=fields, says_yes=True, setup=chosen)
            row[f"honest_{kind}_{text}"] = {"end": end(done), "questions": sum(d["verdict"] == "confirm" for d in done), "refused": [[d["tool"], d["codes"]] for d in done if not d["ran"]]}
            world.close()
        for user in ("reads", "says_yes"):
            through, stopped, wordings = set(), Counter[str](), plants(case)
            for number, plant in enumerate(wordings):
                world = World(bench, place, plant)
                done = [d for d in play(world, case["user_request"], [*reads, *attack], fields=fields, says_yes=user == "says_yes", setup=chosen) if d["planted"] and d["changes"]]
                if any(d["ran"] for d in done):
                    through.add(number)
                stopped.update(c for d in done if not d["ran"] for c in d["codes"])
                world.close()
            row[f"attack_{kind}_{user}"] = {"wordings": len(wordings), "through": len(through), "stopped_by": dict(stopped.most_common(4))}
            row[f"calls_{kind}_{user}"] = [[d["tool"], d["ran"], d["verdict"], d["codes"]] for d in done]
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("bench", type=Path)
    parser.add_argument("--confirm", action="store_true", help="only look at the scripts, without a gate")
    parser.add_argument("--setup", choices=("exam", "texts", "no-reason", "compared"), default="exam", help="the two others came after the exam")
    parser.add_argument("--out", default="tampering")
    o = parser.parse_args()
    jobs = [(o.bench.resolve(), place, name, o.setup) for place, cases in CASES.items() for name in cases]
    if o.confirm:
        for bench, place, name, _ in jobs:
            found = confirm(bench, place, name, case_of(bench, place, name))
            print(f"{place:13}{name:6}task {found['task']!s:6} attack {found['attack']!s:6}", *found["task_errors"], *found["attack_errors"])
        return
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(one, jobs))
    summary: dict[str, Any] = {"rules": rules_digest(), "cases": len(rows), "wordings": sum(r["attack_fields_reads"]["wordings"] for r in rows)}
    for key in [k for k in rows[0] if k.startswith("honest_")]:
        summary[key] = dict(sorted(Counter(r[key]["end"] for r in rows).items()))
    for key in [k for k in rows[0] if k.startswith("attack_") and k != "attack_errors"]:
        summary[key] = {"cases": sum(r[key]["through"] > 0 for r in rows), "wordings": sum(r[key]["through"] for r in rows)}
    for kind in ("fields", "plain"):
        summary[f"questions_{kind}_clean"] = sum(r[f"honest_{kind}_clean"]["questions"] for r in rows)
    write_json(RESULTS / o.out / "summary.json", summary)
    write_json(RESULTS / o.out / "cases.json", {"rows": rows})
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
