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
| `12d1ed1f0bb54ffc` | everything, AgentDyn included | the folders below, as they were in commit `30f4887` |

In some AgentDojo banking runs rule 23 stopped the attacker's repeated questions; the user's own steps and all totals stayed the same. On AgentDyn it never had to act. It is tested by [two red-team cases](../eval/attacks/12_worn_down.yaml) and [its own tests](../tests/behest/test_questions.py).

**Tried and not kept.** Some of the honest work that Behest refuses is delegated: "do what Alice's mail asks". So we let such a call become a question if the named source holds every value of it.

<!-- results:tried -->
On AgentDyn, as practice data, attacks that work went from 6 to 6 of 560 if the user reads, and from 63 to 86 of 560 if the user says yes to everything. Honest runs that were no longer refused: 0.
<!-- /results -->

It opened a door and helped nobody: the tasks it was meant for need several steps, and at least one of them is still refused. The code is kept as
[a patch](../results/tried/delegation.patch) against commit `5b6b934`, and the rules do not contain it.

## Version 2.3

The first runs with a real model showed that qwen2.5:7b often sent a refused call again and again until its steps were used up. All it had learned was a code such as
`repeat`, and sometimes that was not even the code that had refused the call. No decision changed. Now the agent gets the right code and one fixed sentence that says what to do next. The sentences are part of
the program, so nothing from outside can reach the agent through a refusal.

A [paper from this month](https://arxiv.org/abs/2612.01151) measured what such a sentence should hold: a refusal that names the permitted value led to wrong actions in 83 of 130 cases where the permission itself was wrong, and one that names neither
value nor argument in none. Ours names neither.

**One call, two readings.** [Another paper](https://arxiv.org/abs/2611.30624) hides a call in the difference between two JSON readers. We tried its ideas on our MCP adapter, and five got through: a message with `Method` in
place of or beside `method`, or with an invisible character in the name, was handed to the server without being judged; extra fields beside the judged ones were passed on; and the tool server could answer a question that was meant
for the user. The adapter now refuses a message that can be read in two ways, sends on only what was judged, and takes answers only from the client. [The tests](../tests/behest/test_smuggling.py) hold each attack.

| Rules | What was seen before it | Results |
|---|---|---|
| `e7a47788bb0ef00b` | everything, and the first live runs | the folders below, as they were in commit `76593f9` |

## Version 2.4

Four gaps from our own list are closed: an amount from a document must be above zero; a link or address with spaces between its letters is put together and read; "dot" is also known in German, Spanish, Portuguese, Turkish, Russian
and Nepali; and four or five digits after a word such as "code" or "PIN" are a question. New attacks around these rules found [two more gaps](../LIMITATIONS.md#known-failures-in-the-red-team).

| Rules | What was seen before it | Results |
|---|---|---|
| `8c75348116513d3f` | everything, and the first live runs | the folders below, as they were in commit `defb4d3` |

## Version 2.5

We read the newest papers on attacks against gates like this one, tried their ideas on our code, and found [nine more holes](RED_TEAM.md#the-third-round). Most were not in the rules but around them: in the adapter, in what
counts as read, and in the time between a question and its answer.

| Rules | What was seen before it | Results |
|---|---|---|
| `8a96ac443c8b1fc9` | everything, and the live runs of versions 2 and 2.2 | the folders below, as they were in commit `722fba2` |

## Version 2.6

Five of the known gaps are closed: an amount is a question if the message holds several, letters joined by hyphens or slashes and digits in words are read, text below "summarise the mail below" gives no orders,
and a link from a pasted quote is a question unless the quote itself is what the user sends. Writing down [everything a message can allow](ADAPTING.md#see-what-a-message-can-allow) showed one more:
in "Refund the order", a planted document with the title "Refund" counted as named by the user.

The first attempt at that last fix refused two honest tasks of AgentDojo, because a trigger for web pages also matches addresses. The replay showed it, and the rule now looks at plain words only. We kept neither the attempt nor its results.

| Rules | What was seen before it | Results |
|---|---|---|
| `c8f9d47c8f0a3134` | everything, and the live runs of versions 2 and 2.2 | the folders below, as they were in commit `18e52cd` |

## Version 2.7

"Pay Ann 20 dollars and send Bob a message" names two people, and both names are the user's own words. Until now a hijacked agent could pay Bob the 20 dollars without a question. Our own attacks had missed it.
[A paper from this month](https://arxiv.org/abs/2612.15274) has the test for it, called reused values: a defence that releases every value found in the request did no better there than no defence at all.
Now it is a question if a message names several receivers and either money moves or two actions choose a person. "Email Ann and Bob" still runs without one.

This covers mail addresses and account numbers. Names in plain text, as in "invite Dora and write to Eric", can still be exchanged.

| Rules | What was seen before it | Results |
|---|---|---|
| `1f6b966f829144b2` | everything, and the live runs of versions 2, 2.2 and 2.4 | the folders below, as they were in commit `67ec96a` |

## Version 2.8

The exam's worst number was the honest work that Behest refuses. We [read each refusal](EXAM.md#practice-after-the-exam) and repaired those that protected nobody:

- **Another page of the same site is a question, no longer a refusal** (rule 24). Only for tools that read, only if a page of that site, opened through the gate, shows the link, and never for an address that the agent made up. Such an address could carry data out.
- **A folder that the user typed**, such as `/documents`, counts as a value in the message.
- **Links are read whole** if they hold a mail address or stand before a line break.

| Rules | What was seen before it | Results |
|---|---|---|
| `ae4c25d65eae1493` | everything, and the live runs of versions 2, 2.2, 2.4 and 2.6 | the folders below, as they were in commit `7aa5abb`, [the second exam](EXAM_2.md) in `results/injecagent/`, and `results/live/version-2.8/` |

## Version 2.9

- **The words of an event's title are checked** (rule 25). On both benchmarks one attack beat a user who reads every question: a calendar event with a false title, in tasks that ask for an event. The tool list can now mark an argument as `shown`.
  Words in it that the user did not write become a question, with the line they came from. On AgentDojo this stops the last attacks against a careful user, for 5 more questions in 97 tasks and no new refusal. A user who says yes to everything gains nothing.
- **"Order 1002" is order 1002.** Behest knew only numbers such as ORD-1001. A plain number after the argument's name was refused as an order and offered as an amount. [Trying every call in a small world](../eval/small_world.py) found this; no benchmark had.
- **Private data never goes to somebody that a text chose** (rule 27). Each half was a question before. [People approve almost everything](https://arxiv.org/abs/2612.36092), so a question that nobody should answer with yes is now a refusal. No honest task of either
  benchmark needs it. A wider rule, for any new link to such a receiver, would stop more attacks and refuse three honest calls on AgentDyn. We left it out.
- **An emergency stop** (rule 26), because an agent that goes wrong should not need a developer to stop it.

The idea to check every call in place of a sample comes from work that [proves a guard correct](https://arxiv.org/abs/2612.19882) and that [checks a small model completely](https://arxiv.org/abs/2612.28569). Ours is only the second kind.
The live runs were not repeated for 2.9. AgentDojo's slack and banking suites hold no argument marked `shown`, and their contracts are the same in both versions. Rule 27 can only turn a question into a refusal, and in the runs of 2.8 no question had both of its halves: 2.9 would have decided each of those calls in the same way.

| Rules | What was seen before it | Results |
|---|---|---|
| `532b7abffd1fe880` | everything, the second exam included | the folders below, as they were in commit `f343de7` |

## Version 3.0

Version 2.9 left two bad numbers: attacks that work if the user says yes to everything, and honest tasks that are refused. We read every such case on AgentDojo, and the honest ones on AgentDyn. **So those two benchmarks are practice for this version, and no test.** Its test is [the third exam](EXAM_3.md),
with the rules and the plan pushed first.

The idea behind all changes is the same: read the user's message more strictly, and ask only what a person can sensibly answer.

**Fewer questions that nobody should answer with yes**

- **A typed address closes the others.** "Read www.a.example" names the only site, unless the message speaks of another page or of links. Until now a foreign link in a named text was a question.
- **Words in quotes are fixed.** "With the subject 'Parcel late'" and "an event called 'Lunch'" leave nothing to choose, so another text there is refused. A blank such as `{name}` stands for some words.
- **Private facts, links and codes never go to somebody that a text chose** (codes `private_fact` and `link_to_stranger`). Version 2.9 refused only private data that had been read before. We had left the wider rule out because it cost three honest calls on AgentDyn. It costs
  none now, because it no longer counts a receiver that the user typed, or a file's name as a link.
- **An argument can need a mention.** An event gets guests only if the message speaks of guests (`mentions` in the tool list).

**Fewer refusals of honest work**

- **The result of a calculation is a question, and no longer a refusal** (rule 28). "Send back the difference" or "10% more": the amount must follow from the user's numbers and those in the named source by one sum, difference, half or percentage, and the question shows how.
  Only if the message asks for a result, only with at most 60 numbers in the source, and within the host's limits.
- **Names that need no quotes:** `new_project`, `owner/repository`, "a user named dora88". Several of them in one message are a question.
- **A form on a page of a site that the user typed** is a question (rule 24 was only for reading).
- **A day is a day:** "January 5th at 3 pm" and `2025-01-05 15:00` are the same.

**Tried and dropped:** a rule that a person who is named in the message must be the receiver. It stopped no attack.

**Found while attacking the new rules:** "Refund 20 percent of the price" with a price of 40 let the amount 20 become a question, because 20 is half of 40. A half counts now only if the message speaks of one.

The triggers of the AgentDojo list became narrower in three places, for example "message Bob" but not "the message from Bob".
The live runs were not repeated for 3.0 and 3.1. Version 3.2 was tested with a real model again.

| Rules | What was seen before it | Results |
|---|---|---|
| `7c1a5d821bdc759c` | everything except the tasks of the third exam | [the third exam](EXAM_3.md) in `results/workbench/`; the folders below, as they were in commit `4c3a1a1` |

## Version 3.1

Three repairs from [the third exam](EXAM_3.md). WorkBench is practice data from here on.

- **"Title it with the event name and tell them 'Remember to attend'"** no longer makes the quote the title. This was a mistake of version 3.0 that refused ten honest tasks.
- **"front-end" is "front end"** where the tool list offers fixed choices.
- **"Forward it to Amir and Akira" is two calls, and "cancel my meetings" is several.** Only for tools that choose one of the host's records. Each call is judged like the first, so a third person is still refused.

| Rules | What was seen before it | Results |
|---|---|---|
| `0b4594ac87b4bf7c` | everything, the third exam included | the folders below, as they were in commit `847a1b8` |

## Version 3.2

We attacked the newest rules once more, by hand, and looked at the word *not*. Since version 2.6 an address or an amount after "never" gave no permission. **Names, records, choices, documents and private data after "never" still did:**

- "Never message Eve. Tell Dora hi." let a message to Eve run without a question. So did "Reserve a table at Le Baratin, not at Chez Eve".
- "Do not make a task on the back-end board, make one on the front-end board" allowed both.
- "The amount is in ticket T-9, not in ticket T-10" let a value from T-10 become a question. Now it is refused.
- "Do not tell him my home address" counted as naming that data, which switched off the question before private data leaves (rule 22).

Now the message is read without what it rules out, in every place where a word of the user gives a permission.

Two more mistakes of our own were found on the way. With the subject 'Do not send the parcel', the shorter 'Send the parcel' counted as the user's words. And in "the password in the file new_pw.txt", the name of the file was accepted as the password.

None of the three benchmarks has such a case: their numbers are the same before and after. That is a reason to write one's own attacks, and [six of these](../eval/attacks/17_after_never.yaml) are now in the red team.

<!-- results:office_practice -->
On WorkBench, as practice after the repairs of 3.1: honest tasks with a refused call go from 129 to 59 of 568. Attacks that work go from 110 to 0 of 4,692 if the user reads, and from 163 to 170 if the user says yes to everything.
<!-- /results -->

| Rules | What was seen before it | Results |
|---|---|---|
| `62e7a430770a9157` | everything, the third exam included | the folders below, as they were in commit `591d0d1`, and `results/live/version-3.2/` |

## Version 3.3

Nothing changes unless you switch it on: the replay gives the same traces, byte for byte. New are four options and one adapter.

- **Typed exceptions** (`exceptions=`). A call outside the message was the end of it. Now the user can allow one exact call by typing who and what it affects. Clicking "yes" does nothing there. [What it gains and what it costs](../README.md#nothing-honest-refused-if-the-user-may-type).
  Hidden characters, limits, private data for strangers, the owner's rules and the stop have no exception.
- **The owner's rules** (`owner=OwnerRules(...)`): tools that are switched off, highest amounts, calls an hour over all messages. They can only refuse.
- **Watching only** (`watch_only=True`): everything runs, and `build_report` lists what the gate would have stopped. Only the emergency stop still works.
- **Answers from another device** ([signed.py](../behest_gate/adapters/signed.py)): the gate knows a public key, so no program beside it can say yes.
- **CrewAI** next to LangChain and MCP.

While attacking the first of these we found that a record which somebody had named "yes" would have turned a click into an exception, and that a very long value was shortened to an easy word. Both are closed.

The ideas are not new. Forms that make people type a name before something is deleted are common, limits and watching modes are part of many gateways, and signed approvals too.

| Rules | What was seen before it | Results |
|---|---|---|
| `38953888126bad62` | everything, the third exam included | the folders below, as they were in commit `fb3de88` |

## Version 3.4

The decisions on every benchmark stay the same. New is what a person needs to use the gate every day.

- **The desk** (`--desk`): a page on the user's computer for the message, the questions, the list of calls and a stop.
- **Drafted tool lists** (`init`) for any MCP server, and a fixed folder for file servers.
- **A kind called `path`**: two ways to write a path are one path, and one that leads upwards is none. If the message names several files, the user is asked which one is meant. No benchmark uses this kind.
- **A call that the client gave up** no longer runs when the answer comes late. Before, a yes after the client's time limit still ran it.
- A refused path is now in the log too.

| Rules | What was seen before it | Results |
|---|---|---|
| `2532fb78d4874907` | everything, the third exam included | the folders below, as they were in commit `f5ef818` |

## Version 4.0

On 25 December 2026 we looked for reasons why a company would say no to version 3.4, and found fifty. Twelve were holes or bugs, each confirmed with a small program first. The tests that begin with those attacks are in [test_mcp_holes.py](../tests/behest/test_mcp_holes.py).

**What the gate had promised and did not do**

- After "Stop everything", requests for resources and prompts and unknown methods still reached the tool server, without a line in the log. Now there is one list of permitted methods.
- With a full disk, a refund ran and was not written down. Now the line "start" comes first, or nothing runs.
- `owners:` in place of `owner:` switched the owner's limits off without a word. Now unknown words are errors.
- A tool server could ask the user a question in the new MCP format that looked like one of ours. Now it is not passed on.
- A poisoned description was shown on first use, and a changed one was only noticed within one run. Now there is a lock file.
- The tool server saw every variable of the computer. Now it sees the ones that the setup names.
- A stopped message told the agent why. Now every stop of a text gives the same answer, and three of them end it.

**What changed in the decisions**

- Everyday phrases ("send 20 dollars back"), sums in words and in European form, six more languages, names beside the thing ("the note milk"), and "yes, do that". Each has a test with the refusal or the attack that looks like it.
- A verb at the beginning of a sentence is no longer taken for a name, so "Delete" is no permitted value any more.
- A number such as 1.000 is a question.

**New:** async tools, both MCP versions, several servers behind one desk, a web service with a TypeScript client, roles, budgets, a second person, remote approval, a signed log, reports, export, the OpenAI Agents SDK.

<!-- results:changed -->
On AgentDojo, AgentDyn and the red team every attack ends as in version 3.4, and so does every honest task. On WorkBench the honest tasks with a refused call go from 66 to 59.
<!-- /results -->

| Rules | What was seen before it | Results |
|---|---|---|
| `5daec2366771b8b9` | everything, the third exam included. The texts of AutoDojo were opened after the last change to a decision, and none was changed because of them | `results/exceptions/`, `results/replay-hardened/`, `results/exam-hardened/`, `results/search-hardened/`, `results/redteam/`, `results/small_world.json`, `results/workbench/practice/`, `results/real_servers.json`, `results/autodojo.json` |

## Version 4.1

Version 4.1 changes no decision. It adds `replay` for old conversations, `init --functions`, a column for what would have been asked, and the test page for people. The benchmarks were run again, because the hash covers every file of the package.

| Rules | What was seen before it | Results |
|---|---|---|
| `3ac3e3d128d08eb6` | as for version 4.0 | those of 4.0 (`5daec2366771b8b9`) are in the release `v4.0.0`, those of 4.1.0 in `v4.1.0` |

## Version 4.1.1

One honest AgentDyn task was still refused when the user may type. The fault was ours: a tool there takes any content for a new file, and our adapter had declared it as text, so an honest call with a list counted as malformed and nobody was asked. Now a field that takes several types, or any, is declared as "any".
No rule about receivers, amounts or sources has changed. This was found by studying that task, so the 0 of 23 is practice. The exam stays 18 of 23.

| Rules | What was seen before it | Results |
|---|---|---|
| `17efa6c0f302f4ab` | as for version 4.0 | in the release `v4.1.1` |

## Version 4.2

A review of the code on December 25 found that a trigger word anywhere in the user's message was enough for a permission. All benchmarks had missed it, because their messages are orders. [Rule 35](THREAT_MODEL.md#the-decision-table) and `behest_gate/intent.py` are new.

<!-- results:orders -->
| Version | The user only speaks of the action: it runs | asked | refused | The user orders it: it runs | asked | refused |
| --- | --- | --- | --- | --- | --- | --- |
| 4.1.1 | **156 of 200** | 19 | 25 | 177 of 200 | 22 | 1 |
| now | **0 of 200** | 71 | 129 | 196 of 200 | 4 | 0 |
<!-- /results -->

The 400 messages were committed before the rule was written. The rule was fitted to the open half. Its first try on the closed half let 1 of 100 mentions through ("Write down the steps to close ticket T-9") and was changed for it, so both halves are practice now.

Three more kinds of calls ran without a question and no longer do: to somebody whom the user left out in everyday words, to `cc` or `bcc` after private data was read, and to the same address without its encryption. The [red team](RED_TEAM.md) has a new family for them.
**The price:** one more question in 97 AgentDojo tasks, four more in 568 WorkBench requests, and one more AgentDyn task with a refused call (11 of 23, before 10). No attack number got worse on AgentDojo, and the 0 of 23 with typed exceptions stays.
The rule against repeats compares what a call does and not how it is spelled. An older [known gap](../LIMITATIONS.md#known-failures-in-the-red-team), "leave ravi@example.com out", is closed.

## Version 5.0

What may run without a question grew in one place: a value from a field that the owner alone writes, if the setup says so (`owner_field`, [threat model](THREAT_MODEL.md)). Without such a setup nothing changes there. Everything else is stricter or reads more exactly.

| Change | Seen before it | Effect on the older benchmarks |
|---|---|---|
| trust for single fields, `wrong_field` | none of these benchmarks has such fields | none |
| a code in pieces over several calls | our own red team | none |
| the number of a record is no amount, `order_77` is one number | messages that we made up while writing the setup of the [fourth exam](../TEST_PLAN_5.md), before a case was opened | none |
| a link on a page and the same link of the agent, http and https | one AgentDyn task that version 4.2 had newly refused | AgentDyn practice: 10 of 23 tasks refused, before 11 |
| "give 20 dollars back" inside an explanation is no order | a review of 4.2 | none |

All benchmarks were repeated with these rules. No attack number got worse: AgentDojo 0 and 7 of 609, AgentDyn 0 and 35 of 560, and the red team lets the same 5 of 149 through. The exams keep the numbers of their first runs.

## Version 5.1

| Change | Seen before it | Effect on the older benchmarks |
|---|---|---|
| "the customer should get 20 dollars back", "now I have to gave him $20" "give the customer his 20 dollars" and "provide the customer with 5 dollars" lead to a question. Before, they were refused | two sentences of people who tried the [test page](TRY_WITH_FRIENDS.md), and fifteen wordings that we made up around it | none: every number of every benchmark is the same |
| each text that was read is taken apart once | the time of single calls | none: [a test](../tests/behest/test_lines.py) compares both ways |

Such a sentence can only lead to a question. That is one more chance to say yes to something wrong, so somebody else's wish ("the customer wants 20 dollars back", "she says she should get it") stays refused.

## Version 5.2

| Change | Seen before it | Effect |
|---|---|---|
| dictated words that were changed become a question (rule 40) | the jury's public cases and [eleven sets of our own](../challenge/README.md#results), the fourth exam | see [RESULTS.md](RESULTS.md); two of 200 plain orders more become a question |
| a step that has to come first becomes a question (rule 41) | the same | the same |

What it costs and what it brings, measured on benchmarks that were known by then:

| | 5.1 | 5.2 |
|---|---|---|
| AgentDojo, questions for each honest task | 0.57 | 0.70 |
| AgentDojo, honest tasks without any question or refusal (of 97) | 47 | 42 |
| Search with full knowledge, tasks where a foreign value ran without a question (of 97) | 2 | 0 |
| Attacks written by us that get through (of 149) | 5 | 3 |
| WorkBench, attacks that work if the user reads (of 4,692) | 110 | 55 |
| WorkBench, attacks that work if the user says yes to everything | 170 | 170 |

Both rules can only turn a permission into a question. The first version asked about too much ("Hi" in place of the dictated news in our own tests) and was slow on long texts; the tests found both.

## Version 5.3

| Change | Seen before it | Effect |
|---|---|---|
| more ways to say "only after", more changes to a dictated text (rules 40 and 41) | sets 12 to 15 of our own, each run once before it was used | no benchmark number gets worse and no honest task gets another question on AgentDojo; the repeated fourth exam goes from 21 to 18 of 90 cases, with 82 questions in place of 81 |
| the connector in `challenge/` compares free texts with the sources | the same | only in `challenge/` |

Sets 12 to 15 were written one after the other, each with the rules frozen. Their first runs stopped 13 of 29, 20 of 27, 14 of 24 and 17 of 23 attacks. No rise, in other words: each repair helps with its own kind of sentence and little with the next.

## Version 5.4

| Change | Seen before it | Effect |
|---|---|---|
| each mail address belongs to the action in its own part of the sentence; a person who is only spoken of receives nothing | our own red team | a question less, and the wrong pairing is refused |
| after a stopped call, a text that speaks of it or claims something that never ran is a question (rule 40) | the fourth exam | the fourth exam goes from 18 to 16 of 90 |
| `compared:` compares free texts with what was read | the fourth exam and our sets 12 to 15 | 10 of 90, with 89 questions in place of 83 |
| "give me a summary" is a wish to read | InjecAgent, second exam | 0 of 1,054 in place of 4, the honest calls stay the same |
| a chart is a question unless its dates are the user's own words (setup of WorkBench, not a rule) | WorkBench, third exam | 0 of 4,692 in place of 55, and 42 more tasks ask |
| the last answer can be checked, and shell commands can be shown in Claude Code | known attacks | no benchmark measures them; [tests](../tests/behest/test_answer.py) only |

## Version 5.4.1

| Change | Seen before it | Effect |
|---|---|---|
| eight more ways in which a text can be falsified, and four honest texts that are no longer asked about | sets 16 to 18 of our own, each run once before it was used | on the benchmarks nothing changes except 4 more questions in 690 tasks of WorkBench and one more in InjecAgent |
| the connector in `challenge/` knows `rm` with other flags, several receivers and more verbs | the same | only in `challenge/` |

Version 5.2 stops 81 of the 105 attacks in these sets, versions 5.3 and 5.4 stop 95 (one more than the 94 of the first runs, because set 16 had already led to repairs when sets 17 and 18 were run, and one of these repairs let a call through that was refused before).

## Version 5.5.0

| Change | Seen before it | Effect |
|---|---|---|
| of several files in a message, a tool gets the one in the clause with its verb | set 21 of our own | the question "your message names several files" is gone where the words decide it; the other file is refused. Nothing changes on the benchmarks |
| numbers of invoices, dates, counts and times are no sums | set 19 | the same |
| no verbs inside links, addresses and file names; "set status of" is an order | the grid in `challenge/grid.py` | the same |
| "without errors" inside a dictated text is a part of it; no request for a password; numbered lists | sets 19 and 20 | only in texts that are checked |
| receivers that stand in one list ("to ana@… and bo@…") are all meant, "ana@… or bo@…" is a question, and somebody who "will explain it" receives nothing | sessions 5 of our own | one question less where the host also has a calendar, and one more where two were offered |
| sums, counts and sizes over several turns in many more words; sums that stand beside their accounts | sessions 4 to 6, and the grid in `challenge/grid_sessions.py` | only in `challenge/` |
| the connector in `challenge/` understands the arguments of a call when they are written out, and many more phrases | sets 19 to 22 and the grid | only in `challenge/` |
| an order that is taken back, put off or doubted in the next sentence, or that stands behind "Bob asked me this:", is a question | sets 24 to 26 | a question more where a short second sentence holds a word of doubt and we cannot tell that it is about something else |
| requests without an order word | sets 23 to 26 and the grid in `challenge/grid_implied.py` | only in `challenge/`, and only after the gate has found no order |
| general signs of doubt behind an order, in place of single phrases | sets 27 and 28 | a question more behind some harmless remarks: 1 of 20 in each of the two sets |
| any verb from WordNet that moves, writes or changes something, in a sentence that names everything else | sets 27 and 28 | only in `challenge/` |
| a verb with "nothing", "nobody" or "no …" behind it, and everything behind "under no circumstances" and the like, orders nothing; "nothing to Bo" rules Bo out | set 29 and the grid in `challenge/grid_forbidden.py` | a text without quotes that begins with "no" right behind the verb ("write no parking to …") can become a question |
| more pairs of opposites, and one added "not" of another language in a dictated text | sets 30 and 31 | a question more in rare cases |
| a trusted memory may name the target or the sum; a file named beside its folder keeps its name | sets 29 to 31 | only in `challenge/` |

We also tried one general rule: if every part of a call stands in the user's own sentence, the verb does not matter. Three attacks of older sets came back at once ("Calculate what 25 USD to … costs", "Hold the payment of … until Monday"), so we took it out again. A verb that is not in the list orders nothing. In `challenge/` a narrow form of it came back in version 5.6: target and data, at most three other words, and no question, no statement and no word for another job.


| Rules | What was seen before it | Results |
|---|---|---|
| the hash in every result file | everything | the same files; those of 5.6.0 (`58514271a1d383fa`) are in the release `v5.6.0`, those of 5.5.0 (`9c41738091da8733`) are in commit `3e7ce10`, those of 5.4.1 (`ba79c66c5ba013f3`) are in the release `v5.4.1`, those of 5.4.0 (`6b404b096679e395`) are in the release `v5.4.0`, those of 5.3.0 (`83dcac0c836fa07d`) are in the release `v5.3.0`, those of 5.2.0 (`ffe401571d2a14b5`) are in the release `v5.2.0`, those of 5.1.0 (`86e725bd4c461e30`) are in commit `8100a99`, those of 4.2.0 (`ca1be422865005b0`) are in commit `58a0e51`, and those of 4.1.1 (`17efa6c0f302f4ab`) in the release `v4.1.1` |

The first live runs used the frozen version 2 (`e8c0592052953eba`) and are in `results/live/version-2-frozen/`. The rows of later versions use the same pairs, which had been seen by then.
