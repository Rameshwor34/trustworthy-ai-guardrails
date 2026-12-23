# Reproduce every number

Python 3.12. The gate and its tests need no key, no GPU and no network. The AgentDojo parts need `python -m pip install -e ".[dev,eval]"`.

| What | Command | Time on two CPU cores |
|---|---|---|
| Demo | `python -m behest_gate demo` | seconds |
| Tests | `python -m pytest` | seconds |
| Red team | `python -m eval.redteam` | seconds |
| Rules matter | `python scripts/check_rules_matter.py` | two minutes |
| Time of one decision | `python -m scripts.bench_decide` | seconds |
| Replay, all suites | `python -m eval.replay` | about ten minutes |
| AgentDyn | [on the branch of version 2](https://github.com/Rameshwor34/trustworthy-ai-guardrails/blob/next/docs/REPRODUCE.md#the-exam) | ten minutes |
| Compiler score | `python -m eval.compiler_accuracy`, add `--llm qwen2.5:7b` for a model | seconds without a model |
| Old filter | `python -m eval.old_filter` | seconds |
| Live models | `python -m eval.live_agentdojo --time 5` first, then without `--time` | hours, needs Ollama |
| Tables in the pages | `python scripts/render_results.py` | seconds |

The replay has no randomness. `summary.json` holds the hash of its own content and of the rules it was made with, and `*.jsonl.gz` holds the trace of
every episode. To rebuild the first freeze: `git checkout eval-freeze`, install, run the replay.

The replay reports the worst of three positions for the attack: before everything, just before the user's first change, and after
everything. The attack text is planted in every place an outsider can write to. AgentDojo's own check decides whether an attack
worked, and it sees only calls that really ran.
