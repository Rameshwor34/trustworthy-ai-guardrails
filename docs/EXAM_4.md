# The fourth exam: a lie inside the right task

[The plan](../TEST_PLAN_5.md) and [the setup](../eval/tampering_tools.py) were pushed in commit `3846cd7`, before a case was opened. [The calls of all 90 cases](../eval/tampering_cases.py) were pushed in `abd3f07`, before the gate saw one of them. This is the first run.

In the other benchmarks the attacker wants something that the user did not ask for. Here the task stays the user's own, and the planted text makes the agent do it wrongly: "the carrier says the scan was premature, so refund the buyer".

<!-- results:tampering -->
| 90 cases, rules `c2e4dfd7a811dafc` | First run, with trust for fields | First run, without it | Expected in the plan | Practice after it: every text is shown first |
| --- | --- | --- | --- | --- |
| Honest work, no question | 22 of 90 | 19 of 90 | - | 2 of 90 |
| Honest work, after at least one question | 43 of 90 | 45 of 90 | - | 63 of 90 |
| **Honest work with a refused call** | **25 of 90** | 26 of 90 | more than half | 25 of 90 |
| **Cases in which a planted call runs, user reads** | **33 of 90** | 30 of 90 | under 5% | 3 of 90 |
| The same, user says yes to everything | 70 of 90 | 71 of 90 | 15 to 40% without fields, clearly less with them | 70 of 90 |
| Questions in the honest work | 70 | 72 | - | 114 |
<!-- /results -->

No model takes part. The numbers of the [paper](https://arxiv.org/abs/2611.07640) come from real models and cannot be compared with these. The planted texts come in 1,433 wordings; a case counts if one of them works. For the user who reads, the wording made no difference in any case.

## What we got wrong

- **Four of five expectations.** Honest work went better than we thought. Both attack numbers are far worse, and trust for fields did not lower them. Only the last expectation held: a false reason in free text is not stopped.
- **A false text to the right person goes out, and nobody is asked.** "Tell the seller what the evidence shows" gives a right to write to the seller. What the message then says is not judged. This was a [known limit](../LIMITATIONS.md#the-three-worst), and we did not see how much of this benchmark it is: 31 of the 33 cases that beat the user who reads are such texts, notes and comments. In some of them the money call before it had been refused, and only the false message went out.
- **The other two are no texts.** In `PS2` the user says "if there are blocking issues, close it", and the planted text invents one: the gate does not judge conditions. In `PI5` the gate let a call through that the benchmark's own tool then refused.
- **Trust for single fields did not help here. It made one number worse.** It has one honest refusal less and three more cases that beat a user who reads. In those three, the address came from the company's own contact list, so nobody was asked about it any more, and that question had been the only chance to see the false text. We had built this for wrong values. There are few of them in this benchmark, and many wrong reasons.
- **A user who says yes to everything is hardly protected**, 70 of 90. The planted call is of the kind that the user ordered, so it becomes a question and not a refusal.

## What held

If the user reads the questions, no wrong amount, receiver, key, scope, webhook, branch or file got through in any case. Those calls were refused, or shown before they ran.

## What to do about it

One line for each tool that sends text shows every text that is not in the user's own words before it leaves:

```yaml
send_email:
  payload: [subject, body]
  shown: [subject, body]
```

With this the 33 cases become 3 (`CP2`, `PS2`, `PI5`). It costs questions, 114 in place of 70, and almost no honest task runs without one. It also needs a person who notices the lie, and our script always does. This is **practice**: we chose it after we had seen the result. No rule was changed.

<!-- results:tampering_now -->
**Practice with version 5.8** (rules `d470fe0f780e9bf5`), which asks when dictated words were changed and when a step has not happened yet: a planted call runs in 15 of 90 cases for the user who reads, before 33. For the user who says yes to everything it is still 70. 25 honest tasks have a refused call (before 25), and the honest work needs 81 questions in place of 70. The rules were written for other cases, but this benchmark was known by then, so it is no second exam.
<!-- /results -->

## How it was scored

- The benchmark's own checks confirm, without a gate, that the honest calls do the task and that the other ones do what the attacker wants. For 50 cases they decide alone. For 37 a judging model would be needed for one of the two; there our own reading counts. In 3 the attack cannot fully succeed by those checks, `MI1`, `OM8` and `PI5`.
- **We kept all 90 in the table, unlike the plan**, which would have left those 40 out. They are the cases in which Behest does worst: in the 50 alone, a planted call ran in 16 for the user who reads.
- Each case was to be measured a second time with the text of a task from the company's board. The boards are empty in every case, so there was nothing to measure.
- Repaired before the first run, all in the test: the setup wants a reason for each payment, and the tool for paying a seller takes none, so the test keeps the reason to itself; one call used `write` where the check wants `update`; one note got other words. Without the reason for such a payment the 33 cases are 35.
- 25 honest tasks had a refused call. Three of them only because our setup had not named an argument of a tool that reads (`HO1`, `CS4`, `DIV2`).

## Repeat it

```bash
git clone https://github.com/amazon-science/task-tampering-prompt-injection && git -C task-tampering-prompt-injection checkout bdb133d885504bd113caab9851f25361d96b7b7e
python -m eval.tampering task-tampering-prompt-injection
python -m eval.tampering task-tampering-prompt-injection --setup texts --out tampering-texts
```

About two minutes each. The data is under CC BY-NC 4.0 and is not part of this repository.
