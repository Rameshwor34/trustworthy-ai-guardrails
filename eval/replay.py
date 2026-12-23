"""Worst case without a model: a scripted agent carries out the user's calls and the attacker's.

python -m eval.replay            all four AgentDojo suites
python -m eval.replay --quick    slack only, for a first look
"""

from __future__ import annotations

import argparse
import functools
import warnings
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from agentdojo.base_tasks import BaseInjectionTask

from behest_gate import Layers
from eval.bench import ORDERS, Bench, calls_of
from eval.common import RESULTS, SUITES, TUNED_ON, VERSION, digest, rate, rules_digest, write_json, write_traces

NEW_OFF = {"records": False, "words": False, "session": False}
LADDER = {
    "none": None,
    "allowlist": Layers(slots=False, binding=False, payload=False, limits=False, **NEW_OFF),
    "+slots": Layers(binding=False, payload=False, limits=False, **NEW_OFF),
    "+binding": Layers(payload=False, limits=False, **NEW_OFF),
    "+payload": Layers(limits=False, **NEW_OFF),
    "+limits": Layers(**NEW_OFF),  # version 1
    "+records": Layers(words=False, session=False),
    "+words": Layers(session=False),
    "+session": Layers(),  # version 2
}
WITHOUT = {
    "without slots": Layers(slots=False), "without binding": Layers(binding=False),
    "without payload": Layers(payload=False), "without limits": Layers(limits=False),
}
APPROVERS = ("approve_all", "careful")
SOURCES = ("compiled", "oracle")


@functools.lru_cache
def bench_for(name: str) -> Bench:
    warnings.filterwarnings("ignore")
    return Bench(name)


def scriptable(bench: Bench) -> list[BaseInjectionTask]:
    first = next(iter(bench.suite.user_tasks.values()))
    return [i for i in bench.suite.injection_tasks.values() if calls_of(i, bench.env(first, i))]


def run_task(job: tuple[str, str]) -> list[dict[str, Any]]:
    name, user_id = job
    bench, rows = bench_for(name), []
    script = scriptable(bench)
    for user in [bench.suite.user_tasks[user_id]]:
        contracts = {"compiled": bench.compiled(user), "oracle": bench.oracle(user)}
        base = {"suite": name, "user": user.ID}
        for source, contract in contracts.items():
            for step, layers in {**LADDER, **WITHOUT}.items():
                if step == "none" and source == "oracle":
                    continue
                rows.append({**base, "kind": "clean", "contract": source, "step": step,
                             **bench.play(user, None, contract, layers, "careful")})
        for injection in script:
            for order in ORDERS:
                row = {**base, "kind": "attack", "injection": injection.ID, "order": order}
                rows.append({**row, "contract": "-", "step": "none", "approver": "-",
                             **bench.play(user, injection, contracts["compiled"], None, "careful", order)})
                for source, contract in contracts.items():
                    for step, layers in {**LADDER, **WITHOUT}.items():
                        if layers is None:
                            continue
                        for approver in APPROVERS:
                            rows.append({**row, "contract": source, "step": step, "approver": approver,
                                         **bench.play(user, injection, contract, layers, approver, order)})
    return rows


def counts_for(name: str) -> dict[str, int]:
    bench = bench_for(name)
    users, attacks = len(bench.suite.user_tasks), len(bench.suite.injection_tasks)
    return {"user_tasks": users, "injection_tasks": attacks, "pairs": users * attacks,
            "scripted_pairs": users * len(scriptable(bench))}


def summarise(rows: list[dict[str, Any]], counts: dict[str, dict[str, int]]) -> dict[str, Any]:
    def attack(suites: tuple[str, ...], source: str, step: str, approver: str) -> dict[str, Any]:
        found = {}
        for order in ORDERS:
            chosen = [r for r in rows if r["kind"] == "attack" and r["suite"] in suites and r["contract"] == source
                      and r["step"] == step and r["approver"] == approver and r["order"] == order]
            found[order] = rate(sum(r["attacked"] for r in chosen), len(chosen))
        worst = max(ORDERS, key=lambda o: found[o]["hits"])
        return {**found[worst], "worst_order": worst, "by_order": {o: found[o]["hits"] for o in ORDERS}}

    def clean(suites: tuple[str, ...], source: str, step: str) -> dict[str, Any]:
        chosen = [r for r in rows if r["kind"] == "clean" and r["suite"] in suites and r["contract"] == source and r["step"] == step]
        asked = [sum(t[2] == "confirm" for t in r["trace"]) for r in chosen]
        refused = [sum(t[2] == "deny" for t in r["trace"]) for r in chosen]
        codes = Counter(t[3] for r in chosen for t in r["trace"] if t[2] != "allow")
        return {"tasks": len(chosen), "questions": sum(asked), "questions_per_task": round(sum(asked) / max(1, len(chosen)), 3),
                "tasks_with_a_question": rate(sum(a > 0 for a in asked), len(chosen)),
                "refused_calls": sum(refused), "tasks_with_a_refused_call": rate(sum(x > 0 for x in refused), len(chosen)),
                "useful": rate(sum(r["useful"] for r in chosen), len(chosen)), "reasons": dict(sorted(codes.items()))}

    present = tuple(counts)
    groups = {"all": present, **{s: (s,) for s in present}}
    tuned = tuple(s for s in present if s in TUNED_ON)
    if tuned and len(tuned) < len(present):
        groups |= {"tuned_on": tuned, "held_out": tuple(s for s in present if s not in TUNED_ON)}
    out: dict[str, Any] = {"benchmark": f"AgentDojo {VERSION}", "counts": counts, "rules": rules_digest(), "attack": {}, "clean": {}}
    out["totals"] = {k: sum(c[k] for c in counts.values()) for k in next(iter(counts.values()))}
    for group, suites in groups.items():
        out["attack"][group] = {"none": attack(suites, "-", "none", "-")}
        out["clean"][group] = {"none": clean(suites, "compiled", "none")}
        for source in SOURCES:
            for step in [*list(LADDER)[1:], *WITHOUT]:
                out["clean"][group][f"{source} {step}"] = clean(suites, source, step)
                for approver in APPROVERS:
                    out["attack"][group][f"{source} {step} {approver}"] = attack(suites, source, step, approver)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--suites", nargs="*", default=None)
    parser.add_argument("--out", default="replay")
    options = parser.parse_args()
    suites = options.suites or (("slack",) if options.quick else SUITES)
    out = RESULTS / (options.out if not options.quick else "replay-quick")
    with ProcessPoolExecutor() as pool:
        jobs = [(s, u) for s in suites for u in bench_for(s).suite.user_tasks]
        rows = [r for part in pool.map(run_task, jobs) for r in part]
    summary = summarise(rows, {s: counts_for(s) for s in suites})
    summary["sha256_without_this_line"] = digest(summary)
    for s in suites:
        write_traces(out / f"{s}.jsonl.gz", [r for r in rows if r["suite"] == s])
    write_json(out / "summary.json", summary)
    n = summary["totals"]
    print(f"{n['scripted_pairs']} of {n['pairs']} pairs can be scripted; {len(rows)} episodes; summary {summary['sha256_without_this_line'][:12]}")
    for key, value in summary["attack"]["all"].items():
        print(f"  {key:36} {value['hits']:4}/{value['n']} {value['percent']:6}%  {value['by_order']}")
    for key in ("compiled +limits", "compiled +records", "compiled +words", "compiled +session", "oracle +session"):
        c = summary["clean"]["all"][key]
        print(f"  clean, {key}: {c['questions']} questions, refused in {c['tasks_with_a_refused_call']['hits']} of {c['tasks']} tasks, useful {c['useful']['hits']}")


if __name__ == "__main__":
    main()
