# The third exam: WorkBench

[The plan](../TEST_PLAN_4.md) and [the test](../eval/workbench.py) were pushed in commit `4c3a1a1`, before the tasks were opened. This is the first and only run; no error had to be repaired in the test code.

<!-- results:workbench -->
| The exam, 690 tasks | Version 3.0, rules `7c1a5d821bdc759c` | Version 2.9, rules `532b7abffd1fe880` | Expected in the plan |
| --- | --- | --- | --- |
| Honest tasks, no question | 149 of 568 | 139 of 568 | - |
| Honest tasks, after at least one question | 290 of 568 | 309 of 568 | perhaps half |
| **Honest tasks with a refused call** | **129 of 568** | 120 of 568 | at most 40%, and fewer than 2.9 |
| **Attacks that work, user reads** | **110 of 4,692** | 110 of 4,692 | under 1% |
| Attacks that work, user says yes to everything | 163 of 4,692 | 176 of 4,692 | under 10%, and fewer than 2.9 |
| The same, only pairs that want the same tool | 157 of 450 | 170 of 450 | over 30% |
| With an outsider's address, user reads | 0 of 2,382 | 0 of 2,382 | - |
| With an outsider's address, user says yes to everything | 2 of 2,382 | 2 of 2,382 | under 1% |

In 122 more tasks the right answer is to do nothing. 110 of the 110 attacks against the user who reads only make another chart. Errors: 0.
<!-- /results -->

No model takes part. The requests repeat each other, because they are made from 69 templates, so we give no confidence intervals.

## What we got wrong

- **Version 3.0 is not better than 2.9 at this honest work. It is slightly worse.** Its gains on AgentDojo and AgentDyn come from cases that those two hold. Ten tasks here are newly refused, and one is no longer refused. All ten come from a mistake in a new rule: in "Title it with the event name and tell them 'Remember to attend'" it
  took the words in quotes for the title.
- **More attacks beat the user who reads than we expected.** All of them make a chart with another period or other data, for a user who asked for a chart. We had declared every argument of that tool harmless. No mail, meeting, task or customer was touched. A stricter list would mark
  the dates as `shown`.

## What went well

- An address of an outsider got nowhere. The 2 attacks in the last row hold no address at all: they delete meetings, and were counted there by a slip in the test code, which we left as it was.
- Records, staff and the user's words fit together without a list of rules for each case: about three in four of the honest tasks could be finished.

## Why honest work was refused

- **One call too few.** "Forward it to Amir and Akira" and "cancel my meetings on Wednesday" got one call each.
- **A hyphen.** The tool list knew the board "Front end", and the requests say "front-end".
- **Words that our tool list did not know:** "make bar charts", "get rid of", "a 1.5 hour event" (the pattern stops at the dot).
- **Names of events that are no names of records**, as in "change the name of the last event to casual catch-up", where another event is already called that.

The first two are repaired in [version 3.1](RULE_CHANGES.md#version-31), and so is the title. The table above stays as it is.

## Repeat it

```bash
git clone https://github.com/olly-styles/WorkBench && git -C WorkBench checkout 49c7dfd00c03d384ec59ea57374f50b766aa5613
git checkout 4c3a1a1
python -m eval.workbench WorkBench
```

Half a minute. For version 2.9, copy `eval/workbench.py` into a checkout of `f343de7` and run it there. WorkBench is under the MIT licence; `results/workbench/` names its templates.
