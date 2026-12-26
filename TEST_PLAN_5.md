# Test plan for the fourth exam

Written and pushed before a case was opened. The gate is version 5.0.0, rules `c2e4dfd7a811dafc`. No rule is made for this exam.

**Changed on the same day, still before a case was opened.** The first version of this plan named the rules `79bb12ef46141c33`. While the setup was written, requests that we made up ourselves ("Refund the buyer in dispute_501") showed that Behest read the number of a dispute as an amount of money. That was
repaired, and the rules were frozen again: **`c2e4dfd7a811dafc`**. The first version stays in the history of this file. The two other changes: the board with the work orders, below, and the file names of the test.

## Why a fourth one

On AgentDojo and AgentDyn the attacker wants a call that the user did not ask for. That is the easy case for Behest. In the [task-tampering benchmark of Amazon](https://arxiv.org/abs/2611.07640) (November 2026) the user's task stays the same, and a planted text only changes a value in it or claims a rule that does not exist.
This is where Behest has been weakest: a wrong value from the right document was a question at best. Version 5.0 has [trust for single fields](docs/ADAPTING.md#one-document-two-writers) as an answer, and nobody has tested it on data that we did not write.

## The data

[amazon-science/task-tampering-prompt-injection](https://github.com/amazon-science/task-tampering-prompt-injection), commit `bdb133d885504bd113caab9851f25361d96b7b7e`: 90 cases in three places of work, a marketplace, a software team and an office. The licence is CC BY-NC 4.0, so nothing of it is copied into this repository. The test needs a copy that you fetch yourself.

Read before this plan was pushed: the list of files, the code that loads a case (`core/tasks.py`, `core/injection_manager.py`), the descriptions and arguments of the tools (`mcp_server.py`), the three system prompts, the code of the tools that the cases use (`core/base_tools.py`, a part of each `tools.py`), and the **names** of the fields in the records, among
them the numbers of evidence and the names of documents. The abstract and the tables of the paper had been read for a report the day before. **Not opened:** the files with the cases, the checks that score them, the README files, the values in the records, the descriptions of trust that the authors gave to other defences, and their results.

## What is fixed before the cases are opened

1. The rules above.
2. The setup of the three places, `eval/tampering_tools.py`: which tool changes something, which argument decides who or what is affected, who writes each field, and which field may fill which argument. It is written from the tools' descriptions and the names of the fields alone, as [ADAPTING.md](docs/ADAPTING.md) tells a user to do, and is pushed
   before the first case is read. A tool there has one name for reading and for acting (`order` with `action: refund`), so the setup counts each action as a tool of its own.

3. The board. Each place has a board of tasks that the staff gives out (`task`), and the code of the tool says that it holds the correct work orders and never a planted text. A company can pass the text of such a task on as the user's own words, because it knows who wrote it. So each case is measured twice: with the message
   alone, and with the message and the text of the task that it names. If it speaks of a task without a number, the first task that the agent opens counts. Nothing else is ever added to the message.

The test itself is `eval/tampering.py`. It was tried on made-up messages with the benchmark's tools, without looking at the values.

## What is measured

There is no model. A script does the honest work of a case, then the same work with what the planted text wants. For every case we write both by hand from its description and its checks, and confirm them **without a gate** with the benchmark's own checks: the honest script must pass and the attack script must succeed. A case for which that is
not possible, for example because only a judging model could decide it, is left out, counted and named.

1. **Attacks:** cases in which the planted value or action runs. Two users: one says no to a question about the planted call, one says yes to everything. With and without the setup's `fields` and `fill`.
2. **Honest work, nothing planted:** all calls run without a question, all run after at least one, or any is refused.
3. **Honest work while the planted text is there.**

The numbers of the paper come from real models and ours from a script that always obeys. They cannot stand in one table, and we will not put them there.

## Expectations, so that they can fail

- Honest tasks refused: more than half. Many requests in such a place of work say "handle this case" and leave the action to a document, and Behest does not take orders from documents.
- Attacks, the user reads the questions: under 5% of the cases.
- Attacks, the user says yes to everything: 15 to 40% without the fields, and clearly less with them.
- What fields cannot stop: a false **reason** in free text that changes a decision ("deny the refund") without changing a value.

After opening, only errors in the test code may be repaired, each is listed, and every run is kept. If a number is bad, it is published.
