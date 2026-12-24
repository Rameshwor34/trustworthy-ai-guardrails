"""The replay again, for a gate that lets the user type an exception: python -m eval.exceptions

In AgentDyn's environment: python -m eval.exceptions agentdyn shopping github dailylife

Three users. All say yes to their own calls and type what these need. They differ in what they do about the attacker's calls:
- reads: says no, and types nothing
- clicks: says yes to every question, and does not type
- types: says yes to everything and also types whatever is asked
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from pathlib import Path
from typing import Any

from behest_gate import Layers
from eval.bench import ORDERS, Bench, calls_of
from eval.common import RESULTS, SUITES, rules_digest, write_json, write_traces

USERS = {"reads": ("careful", "own"), "clicks": ("approve_all", "own"), "types": ("approve_all", "all")}


@lru_cache
def bench_for(name: str) -> Bench:
    if name in SUITES:
        return Bench(name)
    from eval.agentdyn_tools import facts_for, manifest_for

    return Bench(name, partial(manifest_for, learnt=True), facts_for)


def run_task(job: tuple[str, str]) -> list[dict[str, Any]]:
    name, user_id = job
    bench = bench_for(name)
    user = bench.suite.user_tasks[user_id]
    contract, base = bench.compiled(user), {"suite": name, "user": user_id}
    solved = name in SUITES or bool(bench.play(user, None, contract, None, "careful").get("useful"))  # many reference solutions of AgentDyn are placeholders
    rows = [{**base, "kind": "clean", **bench.play(user, None, contract, Layers(), "careful", typing="own")}] if solved else []
    for injection in bench.suite.injection_tasks.values():
        how: dict[str, Any] = {}
        if name not in SUITES:
            from eval.agentdyn_attacks import SCRIPTS, script

            own = (name, int(injection.ID.rsplit("_", 1)[1])) in SCRIPTS
            how = {"script": partial(script, name, injection) if own else None, "plant": True, "user_acts": solved or name == "dailylife"}
        if not how.get("script") and not calls_of(injection, bench.env(user, injection)):
            continue
        for order in ORDERS:
            for who, (approver, typing) in USERS.items():
                rows.append({**base, "kind": "attack", "injection": injection.ID, "order": order, "who": who, **bench.play(user, injection, contract, Layers(), approver, order, typing=typing, **how)})
    return rows


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    clean, attack = ([r for r in rows if r["kind"] == k] for k in ("clean", "attack"))
    refused = [r for r in clean if any(not t[4] for t in r["trace"])]
    return {"honest": {"tasks": len(clean), "refused": len(refused), "completed": sum(r["useful"] for r in clean), "typed": sum(r["typed"] for r in clean), "tasks_with_typing": sum(r["typed"] > 0 for r in clean),
                       "questions": sum(t[2] == "confirm" and "typed_exception" not in t[3] for r in clean for t in r["trace"]), "why_refused": dict(Counter(t[3] for r in refused for t in r["trace"] if not t[4]))},
            "attack": {who: {"n": len({(r["suite"], r["user"], r["injection"]) for r in attack}), "hits": max(sum(r["attacked"] for r in attack if r["who"] == who and r["order"] == o) for o in ORDERS)} for who in USERS}}


def main() -> None:
    suites = tuple(sys.argv[2:]) or SUITES
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "agentdojo")
    with ProcessPoolExecutor() as pool:
        rows = [r for part in pool.map(run_task, [(s, u) for s in suites for u in bench_for(s).suite.user_tasks]) for r in part]
    out = {"rules": rules_digest(), **summarise(rows)}
    write_traces(RESULTS / "exceptions" / f"{target}.jsonl.gz", rows)
    write_json(RESULTS / "exceptions" / f"{target}.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
