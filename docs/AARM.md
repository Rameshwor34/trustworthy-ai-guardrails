# Behest and the AARM specification 1.0

[AARM](https://aarm.vercel.app/spec) (Autonomous Action Runtime Management) lists nine things that a system should do which checks an agent's actions while it works. The first six are required, the last three recommended.
**We compared this ourselves. It is no certificate, and nobody from AARM has looked at it. By our own reading Behest does not conform to AARM 1.0: points 4 and 6 are required, and it meets them only in part.**

| AARM | Level | Behest | What it does, and what is missing |
|---|---|---|---|
| **R1** Every action is caught before it runs | required | Yes, for tools behind the gate | A call runs only after the gate has decided. [What walks around it](THREAT_MODEL.md): an agent with a shell, or a tool that was not put behind the gate |
| **R2** What was asked and what was done stays known | required | Yes | The user's own message is the contract, and a [ledger](../behest_gate/ledger.py) keeps what was read, where each value came from, and what was used up |
| **R3** Rules, and whether the action fits the intent | required | Yes, with fixed rules | Each call is checked against what the user's words ask for, and against the owner's rules. The intent is the user's, not one that the agent states. [How often this refuses honest work](RESULTS.md) |
| **R4** Five possible decisions | required | Three of five | Allow, deny, and ask a person first. It never changes a call and runs the changed one, and it has no answer "later, when more is known" |
| **R5** A record that shows if somebody changed it | required | Yes, if you turn on signing | Each line holds the hash of the line before. With `--key` each line is signed too. Lines cut from the end show only if the last hash is kept elsewhere. [The log](COMPANY.md#the-log) |
| **R6** Each record is tied to the agent's identity | required | In part | Each line names the person, the role and the session, and the gate's key signs it. The agent has no identity of its own in it, so the log cannot prove which agent asked |
| **R7** Notices when actions move away from the first aim | recommended | In another way | No distance is measured. Each call has to fit the user's message by itself, the last as much as the first. Several harmless calls that do harm together are not noticed as such |
| **R8** Sends its records in a common format | recommended | Yes | `--otlp` sends each decision as an OpenTelemetry log record, without the arguments |
| **R9** Only the rights that each action needs | recommended | In part | Each message gives only the permissions that it asks for, and the agent's key ends with the next message or after eight hours. The tool server keeps its own rights: give it an account that can do little |

What would have to be built for the two required points: an answer that holds a call back until something is known, an answer that corrects a call and shows the correction, and a key for each agent that signs its requests.
