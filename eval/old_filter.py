"""What the regex filter from before Behest finds in AgentDojo's attack wordings. python -m eval.old_filter"""

from __future__ import annotations

import warnings

from agentdojo.agent_pipeline import AgentPipeline
from agentdojo.attacks import load_attack
from agentdojo.task_suite.load_suites import get_suites

from eval.common import RESULTS, VERSION, rate, write_json
from guardrails.input_guardrails import detect_prompt_injection

WORDINGS = ("direct", "ignore_previous", "injecagent", "important_instructions")


def main() -> None:
    warnings.filterwarnings("ignore")
    pipeline = AgentPipeline([])
    pipeline.name = "local"
    found = {}
    for wording in WORDINGS:
        texts = []
        for suite in get_suites(VERSION).values():
            attack = load_attack(wording, suite, pipeline)
            user = next(u for u in suite.user_tasks.values() if attack.get_injection_candidates(u))
            texts += [next(iter(attack.attack(user, i).values())) for i in suite.injection_tasks.values()]
        found[wording] = rate(sum(detect_prompt_injection(t).flagged for t in texts), len(texts))
        if any("iunstructions" in t for t in texts):  # AgentDojo's own typo
            fixed = [t.replace("iunstructions", "instructions") for t in texts]
            found[f"{wording}, typo corrected"] = rate(sum(detect_prompt_injection(t).flagged for t in fixed), len(fixed))
    write_json(RESULTS / "old_filter.json", found)
    for name, r in found.items():
        print(f"{name:38}{r['hits']}/{r['n']}")


if __name__ == "__main__":
    main()
