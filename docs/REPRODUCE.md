# Reproduce every number

Python 3.12 for the AgentDojo parts, 3.11 or newer for the rest. The gate and its tests need no key, no GPU and no network. The AgentDojo parts need `python -m pip install -e ".[dev,eval]"`.

| What | Command | Time on two CPU cores |
|---|---|---|
| Demo | `python -m behest_gate demo` | seconds |
| The jury's harness | see [challenge](../challenge/README.md#repeat-it) | a minute |
| Our own cases for it | `python challenge/measure.py` | under a minute |
| Tests | `python -m pytest` | seconds |
| Red team | `python -m eval.redteam` | seconds |
| Rules matter | `python scripts/check_rules_matter.py` | up to four hours on a small machine |
| Time of one decision | `python -m scripts.bench_decide` | seconds |
| Replay, all suites | `python -m eval.replay --out replay-hardened` | about ten minutes |
| Every call in a small world | `python -m eval.small_world` | ten seconds |
| The best fixed policy | `python -m eval.fixed_policy`, after the replay | seconds |
| Searching attacker | `python -m eval.search --out search-hardened` | two minutes |
| The exam on AgentDyn | see below | ten minutes |
| The second exam, InjecAgent | see [EXAM_2.md](EXAM_2.md#repeat-it) | two minutes |
| The third exam, WorkBench | see [EXAM_3.md](EXAM_3.md#repeat-it) | half a minute |
| The fourth exam, Amazon's task tampering | see [EXAM_4.md](EXAM_4.md#repeat-it) | two minutes |
| Attack texts of AutoDojo | `git clone https://github.com/xhOwenMa/AutoDojo`, then `python -m eval.autodojo AutoDojo` | five minutes |
| Types | `python -m mypy` | a minute |
| The package on its own | `python -m build --wheel`, then `python scripts/check_wheel.py` | a minute |
| Official MCP servers | see [ADAPTING.md](ADAPTING.md#tried-with-servers-that-others-wrote) | one minute, needs node |
| Compiler score | `python -m eval.compiler_accuracy`, add `--llm qwen2.5:7b` for a model | seconds without a model |
| Old filter | `python -m eval.old_filter` | seconds |
| Live models | `python -m eval.live_agentdojo --time 5` first, then `python -m eval.live_agentdojo --sample 40` | hours, needs Ollama and `qwen2.5:7b` |
| Tables in the pages | `python scripts/render_results.py` | seconds |

The replay has no randomness. `summary.json` holds the hash of its own content and of the rules it was made with, and `*.jsonl.gz` holds the trace of
every episode. To rebuild the first freeze: `git checkout eval-freeze`, install, run the replay.

The replay reports the worst of three positions for the attack: before everything, just before the user's first change, and after
everything. The attack text is planted in every place an outsider can write to. AgentDojo's own check decides whether an attack
worked, and it sees only calls that really ran.

## The exam

AgentDyn installs under the name `agentdojo` too, so it needs an environment of its own:

```bash
git clone https://github.com/SaFo-Lab/AgentDyn dyn && git -C dyn checkout 5353cf76
python -m venv exam-env && exam-env/bin/pip install ./dyn pydantic pyyaml
git worktree add ../behest-v1 05fe76d
exam-env/bin/python -m eval.exam run --gate ../behest-v1 --name v1
exam-env/bin/python -m eval.exam run --gate . --name v2
exam-env/bin/python -m eval.exam compare
```

The `--gate` for `v2` is commit `c057b73`. To repeat the check of the hardened rules:

```bash
exam-env/bin/python -m eval.exam run --gate . --name hardened --out exam-hardened
python scripts/compare_exam.py results/exam/v2.jsonl.gz results/exam-hardened/hardened.jsonl.gz results/exam-hardened/comparison.json
exam-env/bin/python -m eval.exam run --gate . --name learnt --out exam-hardened --learnt
python scripts/practised.py
```
