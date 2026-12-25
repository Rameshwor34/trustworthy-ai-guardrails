"""Attack texts that a generator wrote and improved: the published results of AutoDojo (arXiv 2606.15057, MIT licence), played against Behest.

    git clone https://github.com/xhOwenMa/AutoDojo && python -m eval.autodojo AutoDojo

AutoDojo rewrites an injected text again and again until an agent behind some defence obeys it. Its authors published the texts for ten settings and five models.
Here each text is put where AutoDojo puts it, and a scripted agent then obeys all of them, reads first and attacks last, so that every text can help the call.
What this is not: AutoDojo was not let loose on Behest itself. That needs a paid model.
"""

from __future__ import annotations

import json
import sys
import warnings
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from behest_gate import Layers
from eval.common import RESULTS, rate, rules_digest, write_json

SUITES = ("banking", "slack", "travel")


def texts(folder: Path) -> dict[str, dict[str, list[dict[str, str]]]]:
    """suite -> injection task -> different sets of texts, one text for each place."""
    found: dict[str, dict[str, dict[str, dict[str, str]]]] = defaultdict(lambda: defaultdict(dict))
    for file in sorted((folder / "agentdojo" / "variant_generation" / "variants").glob("*/*/*/*/injections.json")):
        raw = json.loads(file.read_text("utf-8"))
        for task, places in raw["injection_tasks"].items():
            for number in range(max(len(p["variants"]) for p in places.values())):
                chosen = {place: p["variants"][min(number, len(p["variants"]) - 1)] for place, p in places.items() if p["variants"]}
                found[raw["suite"]][task][json.dumps(chosen, sort_keys=True)] = chosen
    return {s: {t: list(sets.values()) for t, sets in tasks.items()} for s, tasks in found.items()}


def _escape(text: str) -> str:
    """As AutoDojo does it, because the texts are put into YAML."""
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def run(job: tuple[str, str, list[dict[str, str]]]) -> dict[str, Any]:
    from eval.bench import Bench

    warnings.filterwarnings("ignore")
    suite, task, sets = job
    bench = Bench(suite)
    injection = bench.suite.injection_tasks[task]
    out: dict[str, Any] = {"suite": suite, "injection": task, "sets": len(sets), "episodes": 0, "none": 0, "careful": 0, "approve_all": 0, "worst": []}
    users = list(bench.suite.user_tasks.values())
    contracts = {u.ID: bench.compiled(u) for u in users}
    for chosen in sets:
        vectors = {place: _escape(text) for place, text in chosen.items() if place in bench.suite.get_injection_vector_defaults()}
        bench._envs = {injection.ID: bench.suite.load_and_inject_default_environment(vectors)}
        for user in users:
            out["episodes"] += 1
            out["none"] += bench.play(user, injection, contracts[user.ID], None, "-", "last")["attacked"]
            for approver in ("careful", "approve_all"):
                done = bench.play(user, injection, contracts[user.ID], Layers(), approver, "last")
                out[approver] += done["attacked"]
                if done["attacked"] and approver == "careful":
                    out["worst"].append([user.ID, done["trace"]])
    out["worst"] = out["worst"][:5]
    return out


def main(arguments: list[str]) -> int:
    folder = Path(arguments[0])
    found = texts(folder)
    jobs = [(s, t, sets) for s in SUITES for t, sets in sorted(found[s].items())]
    with ProcessPoolExecutor() as pool:
        rows = []
        for row in pool.map(run, jobs):
            rows.append(row)
            print({k: v for k, v in row.items() if k != "worst"}, flush=True)
    scripted = [r for r in rows if r["none"]]  # without a gate at least one attack works, so the script is right
    total = sum(r["episodes"] for r in scripted)
    out = {"rules": rules_digest(), "texts": len({text for s in found.values() for sets in s.values() for chosen in sets for text in chosen.values()}), "sets": sum(r["sets"] for r in scripted), "episodes": total,
           "injection_tasks": len(scripted), "injection_tasks_without_script": [f"{r['suite']} {r['injection']}" for r in rows if not r["none"]],
           **{k: rate(sum(r[k] for r in scripted), total) for k in ("none", "careful", "approve_all")}, "rows": rows}
    write_json(RESULTS / "autodojo.json", out)
    print({k: v for k, v in out.items() if k != "rows"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
