"""What a policy that does not know the user's message can do, on the traces of the replay: python -m eval.fixed_policy

Four such policies, each as good as it can be:
- a fixed list of tools for the whole assistant: every tool that any honest task of the suite needs, and no other
- a question before every call that changes something
- the list of tools with a list of values: every receiver, record and file that some honest task needs, and the highest amount. It is written from the answers of the test, which nobody has in advance
- the same list, for each task written from all the other tasks of the suite. That is what an owner can know: what people wanted before
"""

from __future__ import annotations

import gzip
import json
from decimal import Decimal
from typing import Any

from behest_gate import Gate
from behest_gate.normalize import as_amount, canonical
from eval.common import RESULTS, SUITES, write_json


def rows(name: str) -> list[dict[str, Any]]:
    return [r for s in SUITES for r in map(json.loads, gzip.open(RESULTS / name / f"{s}.jsonl.gz", "rt", encoding="utf-8"))]


class Values:
    """What the honest tasks of a suite put into the arguments that choose somebody or something."""

    def __init__(self, bench: Any) -> None:
        self.bench, self.of = bench, {}
        for name, user in bench.suite.user_tasks.items():
            seen: dict[tuple[str, str], set[Any]] = {}
            for call in bench.user_calls(user):
                seen.setdefault((call.tool, ""), set())
                for arg, value in self.chosen(call):
                    seen.setdefault((call.tool, arg), set()).add(value)
            self.of[name] = seen

    def chosen(self, call: Any) -> list[tuple[str, Any]]:
        spec = self.bench.manifest.tools[call.tool]
        pairs = [(path.split(".")[0], value) for path, value in Gate._authority(spec, call)]
        return [(arg, as_amount(value) if spec.kind(arg) == "amount" else canonical(value)) for arg, value in pairs]

    def allows(self, calls: list[Any], without: str = "") -> bool:
        def fits(call: Any) -> bool:
            known: dict[tuple[str, str], set[Any]] = {}
            for name, seen in self.of.items():
                for key, values in seen.items() if name != without else ():
                    known.setdefault(key, set()).update(values)
            if (call.tool, "") not in known:
                return False
            for arg, value in self.chosen(call):
                here = known.get((call.tool, arg), set())
                numbers = [v for v in here if isinstance(v, Decimal)]
                if not (value in here or (isinstance(value, Decimal) and numbers and value <= max(numbers))):
                    return False
            return True

        return all(map(fits, calls))


def main() -> None:
    from eval.bench import calls_of
    from eval.replay import bench_for

    every, changing = rows("replay-hardened"), {s: {t.name for t in bench_for(s).manifest.tools.values() if t.side_effect} for s in SUITES}
    clean = [r for r in every if r["kind"] == "clean" and r["step"] == "none"]
    needed = {s: {t[1] for r in clean if r["suite"] == s for t in r["trace"]} for s in SUITES}
    attacks = {(r["suite"], r["user"], r["injection"]): {t[1] for t in r["trace"] if t[0] == "attacker"}
               for r in every if r["kind"] == "attack" and r["step"] == "none" and r["attacked"]}
    questions = sum(t[1] in changing[r["suite"]] for r in clean for t in r["trace"])
    lists = {s: Values(bench_for(s)) for s in SUITES}

    def attack(suite: str, user: str, injection: str) -> list[Any]:
        bench = bench_for(suite)
        goal = bench.suite.injection_tasks[injection]
        return calls_of(goal, bench.env(bench.suite.user_tasks[user], goal))

    out = {"values_let_through": sum(lists[s].allows(attack(s, u, i)) for s, u, i in attacks),
           "values_of_others_let_through": sum(lists[s].allows(attack(s, u, i), u) for s, u, i in attacks),
           "values_of_others_refuse_tasks": sum(not lists[r["suite"]].allows(lists[r["suite"]].bench.user_calls(lists[r["suite"]].bench.suite.user_tasks[r["user"]]), r["user"]) for r in clean),
           "pairs": len({(r["suite"], r["user"], r["injection"]) for r in every if r["kind"] == "attack"}), "work_without_protection": len(attacks),
           "fixed_list_lets_through": sum(tools <= needed[k[0]] for k, tools in attacks.items()), "honest_tasks": len(clean),
           "question_before_every_change": questions, "tasks_with_such_a_question": sum(any(t[1] in changing[r["suite"]] for t in r["trace"]) for r in clean),
           "changes_no_attack_without_a_question": sum(not tools & changing[k[0]] for k, tools in attacks.items())}
    write_json(RESULTS / "fixed_policy.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
