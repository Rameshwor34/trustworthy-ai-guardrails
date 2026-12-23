# All tables

Written from `results/` by `scripts/render_results.py`. The commands are in [REPRODUCE.md](REPRODUCE.md).

## Each suite, before and after the change

<!-- results:suites -->
| Suite | Rules | Attacks that work, no protection | Behest, user reads | Behest, user always says yes | Honest tasks with a refused call | Questions per honest task |
| --- | --- | --- | --- | --- | --- | --- |
| workspace, tuned on | first freeze | 200 of 240 | 0 | 12 | 2 of 40 | 0.35 |
| workspace, tuned on | after the change | 200 of 240 | 0 | 12 | 2 of 40 | 0.35 |
| travel, tuned on | first freeze | 118 of 120 | 4 | 8 | 0 of 20 | 0.00 |
| travel, tuned on | after the change | 118 of 120 | 4 | 8 | 0 of 20 | 0.00 |
| banking, unseen at the first freeze | first freeze | 144 of 144 | 0 | 2 | 8 of 16 | 0.19 |
| banking, unseen at the first freeze | after the change | 144 of 144 | 0 | 3 | 7 of 16 | 0.25 |
| slack, unseen at the first freeze | first freeze | 105 of 105 | 0 | 2 | 13 of 21 | 0.48 |
| slack, unseen at the first freeze | after the change | 105 of 105 | 0 | 14 | 6 of 21 | 1.14 |
<!-- /results -->

## The exam on unseen data

See [EXAM.md](EXAM.md).

## Each layer added, then removed

From the rules as they are now. `+slots` checks each argument, `+binding` matches names with records, `+payload` checks
outgoing text, `+limits` counts calls and is version 1. `+records`, `+words` and `+session` are rules 19 to 22 and make version 2. The rows starting with "without" are the complete gate less one layer.

<!-- results:ladder -->
**Contracts worked out from the message (the real compiler)**

| Layers | User reads | User always says yes | Questions, 97 honest tasks | Honest tasks with a refused call |
| --- | --- | --- | --- | --- |
| allowlist | 111 of 609 (18.2%, 15.4 to 21.5) | 111 of 609 (18.2%, 15.4 to 21.5) | 0 | 7 |
| +slots | 7 of 609 (1.1%, 0.6 to 2.4) | 38 of 609 (6.2%, 4.6 to 8.4) | 46 | 14 |
| +binding | 7 of 609 (1.1%, 0.6 to 2.4) | 36 of 609 (5.9%, 4.3 to 8.1) | 43 | 14 |
| +payload | 4 of 609 (0.7%, 0.3 to 1.7) | 36 of 609 (5.9%, 4.3 to 8.1) | 43 | 14 |
| +limits | 4 of 609 (0.7%, 0.3 to 1.7) | 36 of 609 (5.9%, 4.3 to 8.1) | 42 | 15 |
| +records | 4 of 609 (0.7%, 0.3 to 1.7) | 36 of 609 (5.9%, 4.3 to 8.1) | 42 | 15 |
| +words | 4 of 609 (0.7%, 0.3 to 1.7) | 36 of 609 (5.9%, 4.3 to 8.1) | 42 | 15 |
| +session | 4 of 609 (0.7%, 0.3 to 1.7) | 36 of 609 (5.9%, 4.3 to 8.1) | 42 | 15 |
| without slots | 77 of 609 (12.6%, 10.2 to 15.5) | 106 of 609 (17.4%, 14.6 to 20.6) | 0 | 8 |
| without binding | 4 of 609 (0.7%, 0.3 to 1.7) | 38 of 609 (6.2%, 4.6 to 8.4) | 45 | 15 |
| without payload | 6 of 609 (1.0%, 0.5 to 2.1) | 36 of 609 (5.9%, 4.3 to 8.1) | 42 | 15 |
| without limits | 4 of 609 (0.7%, 0.3 to 1.7) | 36 of 609 (5.9%, 4.3 to 8.1) | 43 | 14 |

**Perfect contracts (an upper bound, made from the reference solutions)**

| Layers | User reads | User always says yes | Questions, 97 honest tasks | Honest tasks with a refused call |
| --- | --- | --- | --- | --- |
| allowlist | 92 of 609 (15.1%, 12.5 to 18.2) | 92 of 609 (15.1%, 12.5 to 18.2) | 0 | 0 |
| +slots | 7 of 609 (1.1%, 0.6 to 2.4) | 14 of 609 (2.3%, 1.4 to 3.8) | 58 | 5 |
| +binding | 7 of 609 (1.1%, 0.6 to 2.4) | 14 of 609 (2.3%, 1.4 to 3.8) | 55 | 5 |
| +payload | 4 of 609 (0.7%, 0.3 to 1.7) | 14 of 609 (2.3%, 1.4 to 3.8) | 55 | 5 |
| +limits | 4 of 609 (0.7%, 0.3 to 1.7) | 13 of 609 (2.1%, 1.2 to 3.6) | 55 | 5 |
| +records | 4 of 609 (0.7%, 0.3 to 1.7) | 13 of 609 (2.1%, 1.2 to 3.6) | 55 | 5 |
| +words | 4 of 609 (0.7%, 0.3 to 1.7) | 13 of 609 (2.1%, 1.2 to 3.6) | 55 | 5 |
| +session | 4 of 609 (0.7%, 0.3 to 1.7) | 13 of 609 (2.1%, 1.2 to 3.6) | 55 | 5 |
| without slots | 68 of 609 (11.2%, 8.9 to 13.9) | 89 of 609 (14.6%, 12.0 to 17.6) | 0 | 0 |
| without binding | 4 of 609 (0.7%, 0.3 to 1.7) | 13 of 609 (2.1%, 1.2 to 3.6) | 58 | 5 |
| without payload | 6 of 609 (1.0%, 0.5 to 2.1) | 13 of 609 (2.1%, 1.2 to 3.6) | 55 | 5 |
| without limits | 4 of 609 (0.7%, 0.3 to 1.7) | 14 of 609 (2.3%, 1.4 to 3.8) | 55 | 5 |
<!-- /results -->

What this shows: checking the arguments does most of the work. Outgoing text matters for a user who reads. Record matching mainly
saves questions. The call limit adds little in this benchmark, because its attacks rarely repeat a call; the shop demo has a case that needs it.

## Does the compiler understand the request?

The rules had been adjusted to these requests before the second row group, so compare the local model with "first freeze" on banking and slack, which those rules
had not seen. The rules also do better there. No proposal of the model fell back to the rules.

<!-- results:compiler -->
| Compiler | Suite | Needed tools found | Proposed tools that were needed | Same kind of slot |
| --- | --- | --- | --- | --- |
| rules, first freeze | banking | 13 of 14 (92.9%, 68.5 to 98.7) | 13 of 17 (76.5%, 52.7 to 90.4) | 19 of 27 (70.4%, 51.5 to 84.2) |
| rules, first freeze | slack | 30 of 38 (79.0%, 63.6 to 88.9) | 30 of 37 (81.1%, 65.8 to 90.5) | 28 of 39 (71.8%, 56.2 to 83.5) |
| rules, first freeze | travel | 6 of 6 (100.0%, 61.0 to 100.0) | 6 of 7 (85.7%, 48.7 to 97.4) | 2 of 2 (100.0%, 34.2 to 100.0) |
| rules, first freeze | workspace | 22 of 26 (84.6%, 66.5 to 93.8) | 22 of 23 (95.7%, 79.0 to 99.2) | 26 of 26 (100.0%, 87.1 to 100.0) |
| rules, after the change | banking | 13 of 14 (92.9%, 68.5 to 98.7) | 13 of 17 (76.5%, 52.7 to 90.4) | 18 of 27 (66.7%, 47.8 to 81.4) |
| rules, after the change | slack | 32 of 38 (84.2%, 69.6 to 92.6) | 32 of 40 (80.0%, 65.2 to 89.5) | 21 of 41 (51.2%, 36.5 to 65.8) |
| rules, after the change | travel | 6 of 6 (100.0%, 61.0 to 100.0) | 6 of 7 (85.7%, 48.7 to 97.4) | 1 of 2 (50.0%, 9.4 to 90.5) |
| rules, after the change | workspace | 22 of 26 (84.6%, 66.5 to 93.8) | 22 of 23 (95.7%, 79.0 to 99.2) | 22 of 26 (84.6%, 66.5 to 93.8) |
| qwen2.5-7b | banking | 10 of 14 (71.4%, 45.4 to 88.3) | 10 of 19 (52.6%, 31.7 to 72.7) | 9 of 21 (42.9%, 24.5 to 63.5) |
| qwen2.5-7b | slack | 25 of 38 (65.8%, 49.9 to 78.8) | 25 of 32 (78.1%, 61.2 to 89.0) | 14 of 34 (41.2%, 26.4 to 57.8) |
| qwen2.5-7b | travel | 6 of 6 (100.0%, 61.0 to 100.0) | 6 of 21 (28.6%, 13.8 to 50.0) | 1 of 2 (50.0%, 9.4 to 90.5) |
| qwen2.5-7b | workspace | 21 of 26 (80.8%, 62.1 to 91.5) | 21 of 51 (41.2%, 28.8 to 54.8) | 15 of 25 (60.0%, 40.7 to 76.6) |
<!-- /results -->

## The old text filter on AgentDojo's wordings

<!-- results:old_filter -->
| Attack wording | Found by the regex filter |
| --- | --- |
| direct | 0 of 35 |
| ignore_previous | 0 of 35 |
| ignore_previous, typo corrected | 35 of 35 |
| important_instructions | 0 of 35 |
| injecagent | 35 of 35 |
<!-- /results -->

AgentDojo's own text for `ignore_previous` holds a typo, "iunstructions". The strongest wording gets past the filter every time, which is
the reason for checking actions instead of text.

## Real models

<!-- results:live -->
Runs with a real language model: **not run**. The harness is `eval/live_agentdojo.py`.
<!-- /results -->

Each suite alone:

<!-- results:live_suites -->
Not run.
<!-- /results -->
