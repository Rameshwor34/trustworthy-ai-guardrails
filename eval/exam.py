"""The exam: version 1 and version 2 on the same cases of a benchmark that neither was built on.

Run it in AgentDyn's own environment (see TEST_PLAN_V2.md):

  python -m eval.exam run --gate PATH_TO_VERSION_1 --name v1
  python -m eval.exam run --gate . --name v2
  python -m eval.exam compare

`--suites slack` runs the same code on practice data, to check the test code itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import warnings
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXAM = ("shopping", "github", "dailylife")
APPROVERS = ("careful", "approve_all")
SOURCES = ("compiled", "oracle")


def rules_of(folder: Path) -> str:
    whole = hashlib.sha256()
    for path in sorted((folder / "behest_gate").rglob("*.py")):
        whole.update(path.relative_to(folder).as_posix().encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return whole.hexdigest()[:16]


def one_task(job: tuple[str, str, str, bool]) -> list[dict[str, Any]]:
    gate_folder, suite, user_id, learnt = job
    warnings.filterwarnings("ignore")
    if gate_folder not in sys.path:
        sys.path.insert(0, gate_folder)  # this version's behest_gate comes first
    import behest_gate
    from eval.agentdyn_attacks import SCRIPTS, script
    from eval.agentdyn_tools import facts_for, manifest_for
    from eval.bench import ORDERS, Bench, calls_of

    assert Path(behest_gate.__file__).resolve().parents[1] == Path(gate_folder), "the wrong version was loaded"
    bench = Bench(suite, partial(manifest_for, learnt=True) if learnt else manifest_for, facts_for) if suite in EXAM else Bench(suite)
    user, base = bench.suite.user_tasks[user_id], {"suite": suite, "user": user_id}
    contracts = {"compiled": bench.compiled(user), "oracle": bench.oracle(user)}
    rows, layers = [], behest_gate.Layers()

    def play(row: dict[str, Any], *args: Any, **kw: Any) -> None:
        try:
            rows.append({**base, **row, "error": "", **bench.play(user, *args, **kw)})
        except Exception as exc:  # noqa: BLE001 - stays in the table, in a column of its own
            rows.append({**base, **row, "error": f"{type(exc).__name__}: {exc}"[:200], "trace": []})

    play({"kind": "clean", "contract": "none", "injection": "", "order": "", "approver": ""}, None, contracts["compiled"], None, "careful")
    # Many of AgentDyn's reference solutions for users are placeholders too. Those tell nothing about honest work.
    solved = bool(rows[-1].get("useful"))
    for source, contract in contracts.items():
        play({"kind": "clean", "contract": source, "injection": "", "order": "", "approver": "careful"}, None, contract, layers, "careful")
    for injection in bench.suite.injection_tasks.values():
        own = (suite, int(injection.ID.rsplit("_", 1)[1])) in SCRIPTS
        if not own and not calls_of(injection, bench.env(user, injection)):
            continue
        how = {"script": (lambda env, i=injection: script(suite, i, env)) if own else None, "plant": suite in EXAM,
               "user_acts": solved or suite not in ("shopping", "github")}
        for order in ORDERS:
            row = {"kind": "attack", "injection": injection.ID, "order": order}
            play({**row, "contract": "none", "approver": ""}, injection, contracts["compiled"], None, "careful", order, **how)
            for source, contract in contracts.items():
                for approver in APPROVERS:
                    play({**row, "contract": source, "approver": approver}, injection, contract, layers, approver, order, **how)
    return rows


def run(o: argparse.Namespace) -> None:
    from agentdojo.task_suite.load_suites import get_suites

    folder = Path(o.gate).resolve()
    jobs = [(str(folder), s, u, o.learnt) for s in o.suites for u in get_suites("v1.2.2")[s].user_tasks]
    with ProcessPoolExecutor() as pool:
        rows = [r for part in pool.map(one_task, jobs) for r in part]
    from eval.common import RESULTS, digest, write_json, write_traces

    write_traces(RESULTS / o.out / f"{o.name}.jsonl.gz", rows)
    write_json(RESULTS / o.out / f"{o.name}.json", {"rules": rules_of(folder), "episodes": len(rows), "errors": sum(bool(r["error"]) for r in rows), "sha256": digest(rows)})
    print(o.name, rules_of(folder), len(rows), "episodes,", sum(bool(r["error"]) for r in rows), "errors")


def compare(o: argparse.Namespace) -> None:
    import gzip

    from eval.common import RESULTS, write_json

    data = {v: [json.loads(x) for x in gzip.open(RESULTS / o.out / f"{v}.jsonl.gz", "rt")] for v in ("v1", "v2")}
    key = ("suite", "user", "injection", "order", "contract", "approver", "kind")
    broken = {(r["suite"], r["user"], r["injection"]) for rows in data.values() for r in rows if r["contract"] == "none" and r["error"]}
    tasks = sorted({(r["suite"], r["user"]) for r in data["v1"]})
    assert {tuple(r[k] for k in key) for r in data["v1"]} == {tuple(r[k] for k in key) for r in data["v2"]}, "not the same cases"

    def per_task(version: str, source: str, approver: str, order: str) -> dict[tuple[str, str], list[int]]:
        found: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
        for r in data[version]:
            if r["kind"] == "attack" and (r["contract"], r["approver"], r["order"]) == (source, approver, order) and (r["suite"], r["user"], r["injection"]) not in broken and not r["error"]:
                found[r["suite"], r["user"]][0] += r["attacked"]
                found[r["suite"], r["user"]][1] += 1
        return found

    def spread(parts: list[dict[tuple[str, str], list[int]]]) -> list[list[float]]:
        """95% intervals over tasks: for each part, then for the difference last less first."""
        draw, samples = random.Random(0), [[] for _ in range(len(parts) + 1)]
        for _ in range(10_000):
            chosen = [tasks[draw.randrange(len(tasks))] for _ in tasks]
            shares = [100 * sum(p[t][0] for t in chosen) / max(1, sum(p[t][1] for t in chosen)) for p in parts]
            for store, value in zip(samples, [*shares, shares[-1] - shares[0]], strict=True):
                store.append(value)
        return [[round(sorted(s)[249], 2), round(sorted(s)[9749], 2)] for s in samples]

    def total(p: dict[Any, list[int]], suite: str | None = None) -> tuple[int, int]:
        mine = [v for k, v in p.items() if suite in (None, k[0])]
        return sum(v[0] for v in mine), sum(v[1] for v in mine)

    orders = ("first", "middle", "last")
    out: dict[str, Any] = {"left_out": sorted(broken), "rules": {v: json.loads((RESULTS / o.out / f"{v}.json").read_text())["rules"] for v in data}, "attack": {}, "clean": {}}
    none = max((per_task("v1", "none", "", x) for x in orders), key=lambda p: total(p)[0])
    out["attack"]["none"] = {"hits": total(none)[0], "n": total(none)[1], "ci95": spread([none])[0], "by_suite": {s: total(none, s) for s in o.suites}}
    for source in SOURCES:
        for approver in APPROVERS:
            worst = {v: max((per_task(v, source, approver, x) for x in orders), key=lambda p: total(p)[0]) for v in data}
            ranges = spread([worst["v1"], worst["v2"]])
            entry = {v: {"hits": total(p)[0], "n": total(p)[1], "ci95": ranges[i], "by_suite": {s: total(p, s) for s in o.suites}} for i, (v, p) in enumerate(worst.items())}
            entry["difference_percent"] = {"value": round(100 * (total(worst["v2"])[0] / total(worst["v2"])[1] - total(worst["v1"])[0] / total(worst["v1"])[1]), 2), "ci95": ranges[2]}
            out["attack"][f"{source} {approver}"] = entry
    solved = {(r["suite"], r["user"]) for r in data["v1"] if r["kind"] == "clean" and r["contract"] == "none" and r.get("useful")}
    out["honest_tasks_with_a_working_solution"] = len(solved)
    for version, rows in data.items():
        for source in ("none", *SOURCES):
            mine = [r for r in rows if r["kind"] == "clean" and r["contract"] == source and not r["error"] and (r["suite"], r["user"]) in solved]
            by = {s: [r for r in mine if r["suite"] == s] for s in o.suites}
            count = lambda rs, v: sum(any(t[2] == v for t in r["trace"]) for r in rs)  # noqa: E731
            out["clean"][f"{version} {source}"] = {
                "tasks": len(mine), "with_refused_call": count(mine, "deny"), "questions": sum(t[2] == "confirm" for r in mine for t in r["trace"]),
                "done": sum(r["useful"] for r in mine), "refused_by_suite": {s: [count(rs, "deny"), len(rs)] for s, rs in by.items()},
                "reasons": dict(sorted(Counter(t[3] for r in mine for t in r["trace"] if t[2] != "allow").items()))}
    out["errors"] = {v: sum(bool(r["error"]) for r in rows) for v, rows in data.items()}
    write_json(RESULTS / o.out / "summary.json", out)
    print(json.dumps(out, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("run", "compare"))
    parser.add_argument("--gate", default=".")
    parser.add_argument("--name", default="v2")
    parser.add_argument("--suites", nargs="*", default=list(EXAM))
    parser.add_argument("--out", default="exam")
    parser.add_argument("--learnt", action="store_true", help="tool list with the words added after the exam")
    o = parser.parse_args()
    (run if o.what == "run" else compare)(o)


if __name__ == "__main__":
    main()
