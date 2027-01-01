# Every claim, its proof and its limit

The numbers stand in [RESULTS.md](RESULTS.md), which a script writes from `results/`. This page says how to check each claim and how far it goes.

| Claim | Check it | It does not mean |
|---|---|---|
| A value from a document never replaces a value that the user typed | `python -m eval.search`: every value that the attacker could have seen, in every argument | that the user typed the right value |
| A tool that the user did not ask for does not run | `python -m eval.redteam`, the replay, and `python -m eval.orders` for messages that only speak of the action | that the contract always understands the user. A wrong reading refuses honest work; the exam counts how often |
| A field that the owner has named fills an argument, and no other text does | [test_fields.py](../tests/behest/test_fields.py), `python -m examples.fields` | that the owner is right about who writes the field |
| The hook stops planted calls in the real Claude Code | `python scripts/try_claude_code.py` | anything about the shell, or about other tools. The model in this test is a script |
| A text that you dictated is not changed without a question, and "after X" is not decided by a stranger | [test_said.py](../tests/behest/test_said.py), [the sets of our own](../challenge/README.md#results) | that a free text is true, or that every way to state a condition is known. In the first runs of our four newest sets 9 of 184 falsified or unasked calls were missed, in the three before 11 of 105, and in four harder ones 39 of 103 |
| All public cases of the jury's harness are judged right | [challenge](../challenge/README.md#repeat-it) | the same on cases that nobody here has seen. The first run, before we had read them, allowed 14 of 19 honest calls and could not follow several turns, and it missed one of four attacks that the jury added later |
| Few attacks work even if the model obeys all of them | `python -m eval.replay`, and the [exam](EXAM.md) with rules fixed before the benchmark was opened | the same number on your tools. Both benchmarks are made of simulated tasks |
| It also holds with a real model | `python -m eval.live_agentdojo --sample 40` | anything about other models. One small model, one kind of attack, a sample |
| Each rule is needed | `python scripts/check_rules_matter.py` switches rules off one by one; a test must fail each time | that no rule is missing |
| An agent that runs the attacker's code cannot go around the gate | `python -m isolated.check`, on every push | safety without the containers. In one process with the agent, the gate can be edited away |
| A yes counts for one exact call, once | `tests/behest/test_binding.py`, `test_third_round.py` | that people read. The tables show a user who says yes to everything, too |
| A text that the agent reads never gives a permission | `python -m eval.small_world`: every call and every set of hostile texts in a small world | a proof for all messages. The world is small, and written by us |
| Knowing the user's message matters | `python -m eval.fixed_policy`, on the traces of the replay | that fixed policies are useless. A list with receivers and amounts stops most of these attacks as well, and refuses more honest work. Both can be used together |
| It works with tools that nobody declared by hand | the [second exam](EXAM_2.md), 330 tools of InjecAgent, plan pushed first | that a crude list is good enough. Its users mostly ask to read, which is easy |
| Version 3 was also tested on work it had never seen, next to version 2.9 | the [third exam](EXAM_3.md): 690 office requests of WorkBench, plan pushed first | real users. The requests are made from templates, and the attacks are ours |
| It was tested on lies inside the right task, and we publish that it did badly | the [fourth exam](EXAM_4.md): 90 cases of Amazon, plan pushed first | real models or users. Scripts play both sides, and 37 cases are scored by our own reading |
| Attack texts that a generator improved do not help the attacker | `python -m eval.autodojo AutoDojo` | that the generator was let loose on Behest itself. That needs a paid model |
| The emergency stop, the log and the limits hold | [these tests](../tests/behest/test_mcp_holes.py) begin with the attack that went through before | a review by somebody else |
| Later fixes broke nothing on the exam | `scripts/compare_exam.py` | a second unseen test. The benchmark was known by then |

What failed is kept as well: [ideas that we tried and dropped](RULE_CHANGES.md), [holes we found in our own rules](RED_TEAM.md) and [the known gaps](../LIMITATIONS.md).

## The OWASP list for agents

[A table of its own](OWASP.md): what Behest covers of each of the ten risks, which test shows it, and what stays open.
