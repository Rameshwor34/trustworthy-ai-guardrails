# Rule changes and freezes

| Tag (commit) | What was seen before it | Results |
|---|---|---|
| `eval-freeze` (`f968951`) | Requests of workspace and travel, the shop demo, the red-team cases. For banking and slack only tool names, signatures and docstrings | `results/replay-frozen/`, `results/compiler/rules-frozen.json` |
| `eval-freeze-1b` (`c780205`) | Everything, including the results of the first freeze | `results/replay/`, `results/compiler/rules.json` |

## Why there is a second freeze

The first run refused at least one honest call in more than half of the banking and slack tasks. The attack
numbers were good, partly because a gate that refuses a lot also refuses attacks. Three things changed:

1. **A slot can hold a written value and a source.** In "add Charlie to the channel starting with External", the
   compiler took the names in the message as the only allowed values. Now a written value runs, a value from
   a source the user named becomes a question, and anything else is still refused. Mail recipients, accounts and amounts
   that the user typed stay strict: another value is refused.
2. **Reading several addresses** no longer runs into the limit of one call.
3. One more word order for "post in a channel".

Banking and slack are practice data from this point on. The numbers after the change show what the rules do
now. They do not show how the rules do on requests nobody has looked at; for that, use the first freeze.
The price of the change is visible: a user who approves everything lets more attacks through.

## Version 2

| Commit | What was seen before it | Results |
|---|---|---|
| `dbb5149` | the test plan, before any new rule | none |
| `c057b73` (tag `eval-freeze-2`) | AgentDojo, the red team, and AgentDyn's tool signatures and field names | `results/exam/`, `results/replay-v2/`, `results/search/` |

Rules 19 to 22 were added: a limit from the host's own records, several values in one source, private words, and private sessions. On AgentDyn they
changed nothing, see [EXAM.md](EXAM.md).

## Version 2.1

The exam was over when we attacked our own rules a second time and found [nine causes](RED_TEAM.md#the-second-round) that let attacks through. They are fixed, and every number that
belongs to version 2 stays as it was.

| Rules | What was seen before it | Results |
|---|---|---|
| `aeab8c63fe49433b` | everything, AgentDyn included | the folders below, as they were in commit `5b6b934` |

## Version 2.2

Two recent papers were the reason. [One](https://arxiv.org/abs/2611.11571) simulates an attacker who keeps asking until a tired user gives in, and stops it with a fixed budget of
questions. [Another](https://arxiv.org/abs/2609.21081) shows that an approval is worth nothing if the question leaves something out. Version 2.1 asked the same question as often as the agent wanted, and
cut long values without saying so.

- **Rule 23:** a call that the user refused is not asked again, and after three times no the gate stops asking for this message.
- **A question shows the whole value**, up to 4,000 characters, and says how many are missing beyond that.

| Rules | What was seen before it | Results |
|---|---|---|
| `12d1ed1f0bb54ffc`, the hash in every result file | everything, AgentDyn included | `results/replay-hardened/`, `results/exam-hardened/`, `results/search-hardened/`, `results/redteam/` |

In some AgentDojo banking runs rule 23 stopped the attacker's repeated questions; the user's own steps and all totals stayed the same. On AgentDyn it never had to act. It is tested by [two red-team cases](../eval/attacks/12_worn_down.yaml) and [its own tests](../tests/behest/test_questions.py).

**Tried and not kept.** Some of the honest work that Behest refuses is delegated: "do what Alice's mail asks". So we let such a call become a question if the named source holds every value of it.

<!-- results:tried -->
On AgentDyn, as practice data, attacks that work went from 6 to 6 of 560 if the user reads, and from 63 to 86 of 560 if the user says yes to everything. Honest runs that were no longer refused: 0.
<!-- /results -->

It opened a door and helped nobody: the tasks it was meant for need several steps, and at least one of them is still refused. The code is kept as
[a patch](../results/tried/delegation.patch) against commit `5b6b934`, and the rules do not contain it.

Runs with a live model were started with the frozen version 2 (`e8c0592052953eba`) and stay with it.
