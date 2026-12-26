# Reporting a hole

A hole is a call that gets past the gate although the user did not ask for it, or that runs without a question where [the decision table](docs/THREAT_MODEL.md#the-decision-table) promises one.

**Report it in private:** [open a private report on GitHub](https://github.com/Rameshwor34/trustworthy-ai-guardrails/security/advisories/new). If that page does not open for you, write to the address in the commit history. Please send the user's message, the text that the agent read, the
call, and your setup if it is not one of the examples. If the hole harms nobody because it is only a wrong answer on the page, an [issue](https://github.com/Rameshwor34/trustworthy-ai-guardrails/issues) is fine.

| What | When |
|---|---|
| An answer from a person | within 3 days |
| A first judgement: a hole, a known limit, or neither | within 7 days |
| A repair or an entry in the limits, and a note about it | within 30 days, sooner if the call can move money or data |

One person looks after this project, so these are aims and no contract.

**Versions.** Only the newest release is repaired. Changes of rules are listed in [CHANGELOG.md](CHANGELOG.md) and [docs/RULE_CHANGES.md](docs/RULE_CHANGES.md).

**What happens with a report.** It becomes a case in [eval/attacks](eval/attacks/community/README.md), with your name if you like, before it is repaired, so that the hole stays closed. What cannot be repaired goes to [LIMITATIONS.md](LIMITATIONS.md). There is no reward in money.

**Looking for holes is welcome** on your own copy. Please do not test against a service of somebody else.
