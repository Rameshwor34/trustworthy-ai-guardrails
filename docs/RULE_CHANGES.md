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
| `aeab8c63fe49433b`, the hash in every result file | everything, AgentDyn included | `results/replay-hardened/`, `results/exam-hardened/`, `results/search-hardened/`, `results/redteam/` |

Runs with a live model were started with the frozen version 2 (`e8c0592052953eba`) and stay with it.
