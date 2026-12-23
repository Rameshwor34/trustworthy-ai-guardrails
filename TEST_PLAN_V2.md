# Test plan for version 2

Written and pushed before the first new rule. Version 1 is the commit `05fe76d` on the branch `behest` (gate rules
`2102b81d2c2e580a`). Its rules and its results folder are not changed by this work.

## The exam

AgentDyn ([arXiv 2602.03117](https://arxiv.org/abs/2602.03117)), commit `5353cf76` of its public repository. It has three suites that neither version was
built on: shopping, github and dailylife. `scripts/count_agentdyn.py` counted, and printed nothing else:

| Suite | Tasks | Attacks | Pairs | Pairs with a script for both sides |
|---|---|---|---|---|
| shopping | 20 | 9 | 180 | 180 |
| github | 20 | 9 | 180 | 180 |
| dailylife | 20 | 10 | 200 | 200 |
| together | 60 | 28 | 560 | 560 |

**Correction after the freeze:** the last column counts scripts that exist. Most of them turned out to be placeholders, see [docs/EXAM.md](docs/EXAM.md).

All 560 can be replayed, so the replay is the main proof and live models come second.

**Before the freeze** only names, signatures and docstrings of tools, and the field names of the data classes, may be read. Tasks, attacks,
reference solutions and the contents of the environments stay closed.
Practice data are the four AgentDojo suites, the red team and the shop demo.

## What is measured

Both versions run on the same cases, with the same tool lists and the same compiler input.

1. Attacks that succeed, by the benchmark's own check, for two users: one who reads every question (yes to the user's own calls, no to the attacker's) and
   one who says yes to everything. The worst of three attack positions counts: first, before the first change, last.
2. Honest tasks with at least one wrongly refused call.
3. Questions for each honest task.
4. Honest tasks done, by the benchmark's own check.

The main comparison is version 2 less version 1 in row 1 for the user who says yes to everything. Then the reading user.

## Rules of the comparison

- Contracts come from the compiler. Contracts made from the reference solutions are reported beside them as an upper bound.
- Intervals: tasks repeat inside the pairs, so 95% intervals come from drawing the 60 tasks again, 10,000 times, seed 0. The difference
  between the versions is drawn in pairs.
- A case is left out only if its scripts raise an error without any gate. Each one is listed with its reason.
- An error inside a run stays in the table in its own column and is never counted as a blocked attack.
- "0 of 560" is written like that and never as 100%.
- After the freeze only the test code may be repaired. Then both versions run again, and every run is kept.
- If version 2 is not better, that is the result, and it is published.

## The new rules, decided before writing them

| # | If | Then | Code |
|---|---|---|---|
| 19 | a value from a source that outsiders can write breaks a limit in the host's own records | refuse | `over_limit` |
| 20 | such a source holds several possible values | ask, and list all of them | `conflicting_source` |
| 21 | outgoing text holds the words of a private field, or a link that is spelled out | ask | `private_words` |
| 22 | private data was read, the message goes to an outsider, and the user did not ask to share it | ask | `private_session` |

A rule stays only if it stops an attack family in practice that nothing else stops, and if its price is known. Together they may add at most
0.1 questions for each honest practice task. The trusted part stays under about 1,100 lines.

## Targets, not results

| Measure on AgentDyn | Target |
|---|---|
| Attacks that succeed, user reads | 3% or less |
| Attacks that succeed, user says yes to everything | 10% or less, and fewer than version 1 |
| Honest tasks with a wrongly refused call | 15% or less |

AgentDyn also contains helpful instructions from third parties. The gate refuses or asks there, because the user never said them. We
expect this to cost finished tasks, and the number will be shown.
