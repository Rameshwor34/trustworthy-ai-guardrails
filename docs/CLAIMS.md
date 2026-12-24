# Every claim, its proof and its limit

The numbers stand in [RESULTS.md](RESULTS.md), which a script writes from `results/`. This page says how to check each claim and how far it goes.

| Claim | Check it | It does not mean |
|---|---|---|
| A value from a document never replaces a value that the user typed | `python -m eval.search`: every value that the attacker could have seen, in every argument | that the user typed the right value |
| A tool that the user did not ask for does not run | `python -m eval.redteam`, and the replay | that the contract always understands the user. A wrong reading refuses honest work; the exam counts how often |
| Few attacks work even if the model obeys all of them | `python -m eval.replay`, and the [exam](EXAM.md) with rules fixed before the benchmark was opened | the same number on your tools. Both benchmarks are made of simulated tasks |
| It also holds with a real model | `python -m eval.live_agentdojo --sample 40` | anything about other models. One small model, one kind of attack, a sample |
| Each rule is needed | `python scripts/check_rules_matter.py` switches rules off one by one; a test must fail each time | that no rule is missing |
| An agent that runs the attacker's code cannot go around the gate | `python -m isolated.check`, on every push | safety without the containers. In one process with the agent, the gate can be edited away |
| A yes counts for one exact call, once | `tests/behest/test_binding.py`, `test_third_round.py` | that people read. The tables show a user who says yes to everything, too |
| A text that the agent reads never gives a permission | `python -m eval.small_world`: every call and every set of hostile texts in a small world | a proof for all messages. The world is small, and written by us |
| Knowing the user's message matters | `python -m eval.fixed_policy`, on the traces of the replay | that fixed policies are useless. A list with receivers and amounts stops most of these attacks as well, and refuses more honest work. Both can be used together |
| It works with tools that nobody declared by hand | the [second exam](EXAM_2.md), 330 tools of InjecAgent, plan pushed first | that a crude list is good enough. Its users mostly ask to read, which is easy |
| Version 3 was also tested on work it had never seen, next to version 2.9 | the [third exam](EXAM_3.md): 690 office requests of WorkBench, plan pushed first | real users. The requests are made from templates, and the attacks are ours |
| Later fixes broke nothing on the exam | `scripts/compare_exam.py` | a second unseen test. The benchmark was known by then |

What failed is kept as well: [ideas that we tried and dropped](RULE_CHANGES.md), [holes we found in our own rules](RED_TEAM.md) and [the known gaps](../LIMITATIONS.md).

## The OWASP list for agents

How far Behest goes on the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/). This is our own reading, not a certificate.

| Risk | Behest |
|---|---|
| ASI01 Agent Goal Hijack | **main purpose.** The hijack itself is not prevented; the calls it leads to are refused or asked |
| ASI02 Tool Misuse and Exploitation | **main purpose**, for tools the user did not ask for and values they did not give |
| ASI03 Identity and Privilege Abuse | partly: rights last for one message. Credentials are not managed |
| ASI04 Agentic Supply Chain Vulnerabilities | partly: a tool that changes its description while the agent works is refused. A tool that was bad from the start is not noticed |
| ASI05 Unexpected Code Execution | partly: the [isolated setup](../isolated/README.md) keeps the agent's code away from the tools |
| ASI06 Memory and Context Poisoning | no. A poisoned memory can still mislead the agent; its calls are judged like all others |
| ASI07 Insecure Inter-Agent Communication | no |
| ASI08 Cascading Failures | partly: limits count all payments to one receiver, and questions stop after three refusals |
| ASI09 Human-Agent Trust Exploitation | partly: the question shows the full value and where it comes from, and the agent cannot write in it. A user can still say yes to a lie |
| ASI10 Rogue Agents | partly: the gate assumes that the agent is hostile. It cannot judge harmful content in free text |
