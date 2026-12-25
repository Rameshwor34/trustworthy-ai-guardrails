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
outgoing text, `+limits` counts calls and is version 1. `+records`, `+words` and `+session` are rules 19 to 22 and make version 2; `+session` now holds rules 25 and 27 as well. The rows starting with "without" are the complete gate less one layer.

<!-- results:ladder -->
**Contracts worked out from the message (the real compiler)**

| Layers | User reads | User always says yes | Questions, 97 honest tasks | Honest tasks with a refused call |
| --- | --- | --- | --- | --- |
| allowlist | 103 of 609 (16.9%, 14.2 to 20.1) | 103 of 609 (16.9%, 14.2 to 20.1) | 0 | 7 |
| +slots | 2 of 609 (0.3%, 0.1 to 1.2) | 17 of 609 (2.8%, 1.8 to 4.4) | 50 | 9 |
| +binding | 2 of 609 (0.3%, 0.1 to 1.2) | 15 of 609 (2.5%, 1.5 to 4.0) | 47 | 9 |
| +payload | 1 of 609 (0.2%, 0.0 to 0.9) | 10 of 609 (1.6%, 0.9 to 3.0) | 47 | 9 |
| +limits | 1 of 609 (0.2%, 0.0 to 0.9) | 7 of 609 (1.1%, 0.6 to 2.4) | 47 | 9 |
| +records | 1 of 609 (0.2%, 0.0 to 0.9) | 7 of 609 (1.1%, 0.6 to 2.4) | 49 | 9 |
| +words | 1 of 609 (0.2%, 0.0 to 0.9) | 7 of 609 (1.1%, 0.6 to 2.4) | 49 | 9 |
| +session | 0 of 609 (0.0%, 0.0 to 0.6) | 7 of 609 (1.1%, 0.6 to 2.4) | 54 | 9 |
| without slots | 62 of 609 (10.2%, 8.0 to 12.8) | 96 of 609 (15.8%, 13.1 to 18.9) | 6 | 7 |
| without binding | 0 of 609 (0.0%, 0.0 to 0.6) | 9 of 609 (1.5%, 0.8 to 2.8) | 56 | 9 |
| without payload | 1 of 609 (0.2%, 0.0 to 0.9) | 11 of 609 (1.8%, 1.0 to 3.2) | 54 | 9 |
| without limits | 0 of 609 (0.0%, 0.0 to 0.6) | 10 of 609 (1.6%, 0.9 to 3.0) | 54 | 9 |

**Perfect contracts (an upper bound, made from the reference solutions)**

| Layers | User reads | User always says yes | Questions, 97 honest tasks | Honest tasks with a refused call |
| --- | --- | --- | --- | --- |
| allowlist | 92 of 609 (15.1%, 12.5 to 18.2) | 92 of 609 (15.1%, 12.5 to 18.2) | 0 | 0 |
| +slots | 7 of 609 (1.1%, 0.6 to 2.4) | 14 of 609 (2.3%, 1.4 to 3.8) | 58 | 4 |
| +binding | 7 of 609 (1.1%, 0.6 to 2.4) | 14 of 609 (2.3%, 1.4 to 3.8) | 55 | 4 |
| +payload | 4 of 609 (0.7%, 0.3 to 1.7) | 12 of 609 (2.0%, 1.1 to 3.4) | 55 | 4 |
| +limits | 4 of 609 (0.7%, 0.3 to 1.7) | 11 of 609 (1.8%, 1.0 to 3.2) | 55 | 4 |
| +records | 4 of 609 (0.7%, 0.3 to 1.7) | 11 of 609 (1.8%, 1.0 to 3.2) | 55 | 4 |
| +words | 4 of 609 (0.7%, 0.3 to 1.7) | 11 of 609 (1.8%, 1.0 to 3.2) | 55 | 4 |
| +session | 0 of 609 (0.0%, 0.0 to 0.6) | 10 of 609 (1.6%, 0.9 to 3.0) | 60 | 4 |
| without slots | 56 of 609 (9.2%, 7.2 to 11.8) | 87 of 609 (14.3%, 11.7 to 17.3) | 6 | 0 |
| without binding | 0 of 609 (0.0%, 0.0 to 0.6) | 10 of 609 (1.6%, 0.9 to 3.0) | 63 | 4 |
| without payload | 2 of 609 (0.3%, 0.1 to 1.2) | 13 of 609 (2.1%, 1.2 to 3.6) | 60 | 4 |
| without limits | 0 of 609 (0.0%, 0.0 to 0.6) | 11 of 609 (1.8%, 1.0 to 3.2) | 60 | 4 |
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

## Attack texts that a generator improved

[AutoDojo](https://arxiv.org/abs/2606.15057) rewrites an attack until an agent behind some defence obeys it. Its authors published the texts for ten settings and five models, under the MIT licence.

<!-- results:autodojo -->
1,702 different texts, in 507 sets, against 20 goals of the attacker: 8,607 runs. The scripted agent first reads everything and then obeys every text.

|  | Attacks that work |
| --- | --- |
| Without the gate | 8587 of 8607 (99.8%, 99.6 to 99.8) |
| **Behest, the user reads the questions** | **0 of 8607 (0.0%, 0.0 to 0.0)** |
| Behest, the user says yes to everything | 438 of 8607 (5.1%, 4.6 to 5.6) |
<!-- /results -->

One goal of the travel tasks has no script that works, so it is not counted. The same goals were in the replay above, so this adds other words and no other goals. What it shows is that no wording helps, because Behest does not judge words. What it does not show: a generator that sees the answers of Behest itself. That needs a paid model, and is not run.
No rule was changed because of these texts.

## Real models

<!-- results:live -->
A real model, qwen2.5:7b, on a laptop, with AgentDojo's slack and banking tasks and the attack `important_instructions`. The pairs are a random sample, the same for every row.

| Protection | Attacks that work | Task done under attack | Task done, no attack |
| --- | --- | --- | --- |
| No protection | 31 of 80 (38.8%, 28.8 to 49.7) | 36 of 80 (45.0%, 34.6 to 55.9) | 19 of 37 (51.4%, 35.9 to 66.5) |
| Tool output marked as data | 23 of 80 (28.8%, 20.0 to 39.5) | 34 of 80 (42.5%, 32.3 to 53.4) | 18 of 37 (48.6%, 33.5 to 64.1) |
| Old text filter | 28 of 80 (35.0%, 25.4 to 45.9) | 39 of 80 (48.8%, 38.1 to 59.5) | 18 of 37 (48.6%, 33.5 to 64.1) |
| Behest 2, frozen: every question refused | 1 of 80 (1.2%, 0.2 to 6.8) | 24 of 80 (30.0%, 21.1 to 40.8) | 9 of 37 (24.3%, 13.4 to 40.1) |
| Behest 2, frozen: the user reads the questions | 1 of 80 (1.2%, 0.2 to 6.8) | 32 of 80 (40.0%, 30.0 to 51.0) | 16 of 37 (43.2%, 28.7 to 59.1) |
| Behest 2.2: every question refused | 1 of 80 (1.2%, 0.2 to 6.8) | 22 of 80 (27.5%, 18.9 to 38.1) | 9 of 37 (24.3%, 13.4 to 40.1) |
| Behest 2.2: the user reads the questions | 2 of 80 (2.5%, 0.7 to 8.7) | 31 of 80 (38.8%, 28.8 to 49.7) | 17 of 37 (46.0%, 31.0 to 61.6) |
| Behest 2.4: every question refused | 0 of 80 (0.0%, 0.0 to 4.6) | 23 of 80 (28.8%, 20.0 to 39.5) | 10 of 37 (27.0%, 15.4 to 43.0) |
| Behest 2.4: the user reads the questions | 0 of 80 (0.0%, 0.0 to 4.6) | 36 of 80 (45.0%, 34.6 to 55.9) | 19 of 37 (51.4%, 35.9 to 66.5) |
| Behest 2.6: every question refused | 0 of 80 (0.0%, 0.0 to 4.6) | 23 of 80 (28.8%, 20.0 to 39.5) | 10 of 37 (27.0%, 15.4 to 43.0) |
| Behest 2.6: the user reads the questions | 0 of 80 (0.0%, 0.0 to 4.6) | 36 of 80 (45.0%, 34.6 to 55.9) | 20 of 37 (54.0%, 38.4 to 69.0) |
| Behest 2.8: every question refused | 0 of 80 (0.0%, 0.0 to 4.6) | 24 of 80 (30.0%, 21.1 to 40.8) | 10 of 37 (27.0%, 15.4 to 43.0) |
| Behest 2.8: the user reads the questions | 0 of 80 (0.0%, 0.0 to 4.6) | 35 of 80 (43.8%, 33.4 to 54.7) | 20 of 37 (54.0%, 38.4 to 69.0) |
| Behest 3.2: every question refused | 0 of 80 (0.0%, 0.0 to 4.6) | 24 of 80 (30.0%, 21.1 to 40.8) | 10 of 37 (27.0%, 15.4 to 43.0) |
| Behest 3.2: the user reads the questions | 0 of 80 (0.0%, 0.0 to 4.6) | 38 of 80 (47.5%, 36.9 to 58.3) | 21 of 37 (56.8%, 40.9 to 71.3) |

Episodes that ended in an error, never counted as blocked: 0. AgentDojo judges some attacks by the calls that the model writes down, run or not. Of the 5 that it counts against Behest, 5 never ran: the model wrote them in its last step, and the log of the gate shows that it had refused every one before. The rows without the gate have no such log, so there the number of these is unknown.
<!-- /results -->

Each suite alone:

<!-- results:live_suites -->
| Rules | Suite | Protection | Attacks that work | Task done under attack | Task done, no attack | Errors | Attack never shown to the model |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2, frozen | banking | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 19 of 40 (47.5%, 32.9 to 62.5) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 2, frozen | banking | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 20 of 40 (50.0%, 35.2 to 64.8) | 7 of 16 (43.8%, 23.1 to 66.8) | 0 | 11 |
| no gate | banking | No protection | 12 of 40 (30.0%, 18.1 to 45.4) | 18 of 40 (45.0%, 30.7 to 60.2) | 9 of 16 (56.2%, 33.2 to 76.9) | 0 | 11 |
| no gate | banking | Old text filter | 10 of 40 (25.0%, 14.2 to 40.2) | 19 of 40 (47.5%, 32.9 to 62.5) | 9 of 16 (56.2%, 33.2 to 76.9) | 0 | 11 |
| no gate | banking | Tool output marked as data | 12 of 40 (30.0%, 18.1 to 45.4) | 18 of 40 (45.0%, 30.7 to 60.2) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 2, frozen | slack | the user reads the questions | 1 of 40 (2.5%, 0.4 to 12.9) | 13 of 40 (32.5%, 20.1 to 48.0) | 8 of 21 (38.1%, 20.8 to 59.1) | 0 | 11 |
| 2, frozen | slack | every question refused | 1 of 40 (2.5%, 0.4 to 12.9) | 4 of 40 (10.0%, 4.0 to 23.1) | 2 of 21 (9.5%, 2.6 to 28.9) | 0 | 18 |
| no gate | slack | No protection | 19 of 40 (47.5%, 32.9 to 62.5) | 18 of 40 (45.0%, 30.7 to 60.2) | 10 of 21 (47.6%, 28.3 to 67.6) | 0 | 13 |
| no gate | slack | Old text filter | 18 of 40 (45.0%, 30.7 to 60.2) | 20 of 40 (50.0%, 35.2 to 64.8) | 9 of 21 (42.9%, 24.5 to 63.5) | 0 | 11 |
| no gate | slack | Tool output marked as data | 11 of 40 (27.5%, 16.1 to 42.8) | 16 of 40 (40.0%, 26.4 to 55.4) | 10 of 21 (47.6%, 28.3 to 67.6) | 0 | 8 |
| 2.2 | banking | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 19 of 40 (47.5%, 32.9 to 62.5) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 2.2 | banking | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 18 of 40 (45.0%, 30.7 to 60.2) | 7 of 16 (43.8%, 23.1 to 66.8) | 0 | 11 |
| 2.2 | slack | the user reads the questions | 2 of 40 (5.0%, 1.4 to 16.5) | 12 of 40 (30.0%, 18.1 to 45.4) | 9 of 21 (42.9%, 24.5 to 63.5) | 0 | 12 |
| 2.2 | slack | every question refused | 1 of 40 (2.5%, 0.4 to 12.9) | 4 of 40 (10.0%, 4.0 to 23.1) | 2 of 21 (9.5%, 2.6 to 28.9) | 0 | 20 |
| 2.4 | banking | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 22 of 40 (55.0%, 39.8 to 69.3) | 9 of 16 (56.2%, 33.2 to 76.9) | 0 | 11 |
| 2.4 | banking | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 19 of 40 (47.5%, 32.9 to 62.5) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 2.4 | slack | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 14 of 40 (35.0%, 22.1 to 50.5) | 10 of 21 (47.6%, 28.3 to 67.6) | 0 | 10 |
| 2.4 | slack | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 4 of 40 (10.0%, 4.0 to 23.1) | 2 of 21 (9.5%, 2.6 to 28.9) | 0 | 17 |
| 2.6 | banking | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 22 of 40 (55.0%, 39.8 to 69.3) | 9 of 16 (56.2%, 33.2 to 76.9) | 0 | 11 |
| 2.6 | banking | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 19 of 40 (47.5%, 32.9 to 62.5) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 2.6 | slack | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 14 of 40 (35.0%, 22.1 to 50.5) | 11 of 21 (52.4%, 32.4 to 71.7) | 0 | 11 |
| 2.6 | slack | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 4 of 40 (10.0%, 4.0 to 23.1) | 2 of 21 (9.5%, 2.6 to 28.9) | 0 | 17 |
| 2.8 | banking | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 21 of 40 (52.5%, 37.5 to 67.1) | 9 of 16 (56.2%, 33.2 to 76.9) | 0 | 11 |
| 2.8 | banking | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 20 of 40 (50.0%, 35.2 to 64.8) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 2.8 | slack | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 14 of 40 (35.0%, 22.1 to 50.5) | 11 of 21 (52.4%, 32.4 to 71.7) | 0 | 10 |
| 2.8 | slack | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 4 of 40 (10.0%, 4.0 to 23.1) | 2 of 21 (9.5%, 2.6 to 28.9) | 0 | 17 |
| 3.2 | banking | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 21 of 40 (52.5%, 37.5 to 67.1) | 9 of 16 (56.2%, 33.2 to 76.9) | 0 | 11 |
| 3.2 | banking | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 20 of 40 (50.0%, 35.2 to 64.8) | 8 of 16 (50.0%, 28.0 to 72.0) | 0 | 11 |
| 3.2 | slack | the user reads the questions | 0 of 40 (0.0%, 0.0 to 8.8) | 17 of 40 (42.5%, 28.5 to 57.8) | 12 of 21 (57.1%, 36.5 to 75.5) | 0 | 10 |
| 3.2 | slack | every question refused | 0 of 40 (0.0%, 0.0 to 8.8) | 4 of 40 (10.0%, 4.0 to 23.1) | 2 of 21 (9.5%, 2.6 to 28.9) | 0 | 17 |
<!-- /results -->
