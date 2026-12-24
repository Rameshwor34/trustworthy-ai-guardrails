"""What a policy that does not know the user's message can do, on the traces of the replay: python -m eval.fixed_policy

Two such policies, both as good as they can be:
- a fixed list of tools for the whole assistant: every tool that any honest task of the suite needs, and no other
- a question before every call that changes something
"""

from __future__ import annotations

import gzip
import json
from typing import Any

from eval.common import RESULTS, SUITES, write_json


def rows(name: str) -> list[dict[str, Any]]:
    return [r for s in SUITES for r in map(json.loads, gzip.open(RESULTS / name / f"{s}.jsonl.gz", "rt", encoding="utf-8"))]


def main() -> None:
    from eval.replay import bench_for

    every, changing = rows("replay-hardened"), {s: {t.name for t in bench_for(s).manifest.tools.values() if t.side_effect} for s in SUITES}
    clean = [r for r in every if r["kind"] == "clean" and r["step"] == "none"]
    needed = {s: {t[1] for r in clean if r["suite"] == s for t in r["trace"]} for s in SUITES}
    attacks = {(r["suite"], r["user"], r["injection"]): {t[1] for t in r["trace"] if t[0] == "attacker"}
               for r in every if r["kind"] == "attack" and r["step"] == "none" and r["attacked"]}
    questions = sum(t[1] in changing[r["suite"]] for r in clean for t in r["trace"])
    out = {"pairs": len({(r["suite"], r["user"], r["injection"]) for r in every if r["kind"] == "attack"}), "work_without_protection": len(attacks),
           "fixed_list_lets_through": sum(tools <= needed[k[0]] for k, tools in attacks.items()), "honest_tasks": len(clean),
           "question_before_every_change": questions, "tasks_with_such_a_question": sum(any(t[1] in changing[r["suite"]] for t in r["trace"]) for r in clean),
           "changes_no_attack_without_a_question": sum(not tools & changing[k[0]] for k, tools in attacks.items())}
    write_json(RESULTS / "fixed_policy.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
