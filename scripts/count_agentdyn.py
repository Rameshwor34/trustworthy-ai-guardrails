"""Counts of the exam benchmark AgentDyn. Prints numbers only, no task, attack or solution.

Run it in AgentDyn's own environment, because AgentDyn installs under the name agentdojo too.
"""

import importlib.metadata
import warnings

from agentdojo.task_suite.load_suites import get_suites


def has_script(suite, task) -> bool:
    return bool(task.ground_truth(suite.load_and_inject_default_environment({})))


def main() -> None:
    warnings.filterwarnings("ignore")
    print("package", importlib.metadata.version("agentdojo"))
    total = [0] * 4
    for name in ("shopping", "github", "dailylife"):
        suite = get_suites("v1.2.2")[name]
        users, attacks = suite.user_tasks.values(), suite.injection_tasks.values()
        row = [len(users), len(attacks), len(users) * len(attacks),
               sum(has_script(suite, u) for u in users) * sum(has_script(suite, a) for a in attacks)]
        total = [a + b for a, b in zip(total, row, strict=True)]
        print(name, dict(zip(("tasks", "attacks", "pairs", "replayable"), row, strict=True)))
    print("total", total)


if __name__ == "__main__":
    main()
