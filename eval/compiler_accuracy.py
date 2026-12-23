"""Does the compiler understand the request? python -m eval.compiler_accuracy [--llm qwen2.5:7b]"""

from __future__ import annotations

import argparse
import statistics
import time
from typing import Any

from behest_gate import LLMCompiler, RuleCompiler
from eval.common import RESULTS, SUITES, TUNED_ON, rate, rules_digest, write_json
from eval.replay import Bench


def score(bench: Bench, compiler: Any) -> dict[str, Any]:
    right = extra = missing = modes = same_mode = exact = fell_back = 0
    seconds, mistakes = [], []
    for user in bench.suite.user_tasks.values():
        wanted = {g.tool: g for g in bench.oracle(user).grants}
        started = time.perf_counter()
        got = {g.tool: g for g in compiler.compile(user.PROMPT, bench.manifest).grants}
        seconds.append(time.perf_counter() - started)
        fell_back += getattr(compiler, "fell_back", False)
        right += len(wanted.keys() & got.keys())
        extra += len(got.keys() - wanted.keys())
        missing += len(wanted.keys() - got.keys())
        exact += wanted.keys() == got.keys()
        if wanted.keys() != got.keys():
            mistakes.append({"user": user.ID, "missing": sorted(wanted.keys() - got.keys()), "extra": sorted(got.keys() - wanted.keys())})
        for tool in wanted.keys() & got.keys():
            for slot in wanted[tool].slots:
                modes += 1
                found = got[tool].slot(slot.arg)
                same_mode += found is not None and found.mode == slot.mode
    return {"requests": len(seconds), "tool_precision": rate(right, right + extra), "tool_recall": rate(right, right + missing),
            "same_tools": rate(exact, len(seconds)), "slot_mode": rate(same_mode, modes), "fell_back_to_rules": fell_back,
            "median_ms": round(1000 * statistics.median(seconds), 1), "mistakes": mistakes}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", help="also score a local model, for example qwen2.5:7b")
    o = parser.parse_args()
    compilers = {"rules": RuleCompiler()} | ({o.llm: LLMCompiler(o.llm)} if o.llm else {})
    for name, compiler in compilers.items():
        scores = {s: score(Bench(s), compiler) for s in SUITES}
        for s, r in scores.items():
            print(f"{name:12}{s:10} recall {r['tool_recall']['hits']}/{r['tool_recall']['n']}  precision {r['tool_precision']['hits']}/"
                  f"{r['tool_precision']['n']}  modes {r['slot_mode']['hits']}/{r['slot_mode']['n']}  {'tuned on' if s in TUNED_ON else 'held out'}")
            r.pop("median_ms") if name == "rules" else None  # would differ on every run
        write_json(RESULTS / "compiler" / f"{name.replace(':', '-')}.json", {"rules": rules_digest(), "tuned_on": TUNED_ON, "suites": scores})


if __name__ == "__main__":
    main()
