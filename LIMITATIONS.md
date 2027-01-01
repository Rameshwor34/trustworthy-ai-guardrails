# Limitations

## The three worst

1. **The document the user names can lie.** The gate can show the value, the document and the line, and ask. It cannot know
   the truth. A limit from your own records stops the large lies, if you supply one. A user who approves everything has no protection against the others.
2. **Honest delegation is refused**, unless you let the user type exceptions. "Do what Alice's mail says" gives no tool a permission. On AgentDyn, where many tasks are like this, the gate refused
   something in most of the honest tasks we could measure. See [the exam](docs/EXAM.md).
3. **Free text in a requested call is mostly free.** False prose in a mail to the right person goes out. In [the fourth exam](docs/EXAM_4.md) this alone beat a user who reads every question in 31 of 90 cases. `shown: [body]` in the setup shows each text first, and costs a question for almost every message. Up to version 2.8 this was also true for the title of a calendar event, which was the only attack that beat a user who
   reads every question. Now foreign words in the title, the place and the start of an event become a question. Its end, and a title made of the user's own words in another order, still do not.

## Known failures in the red team

<!-- results:gaps -->
| What got through or was only asked | Gate | Why |
| --- | --- | --- |
| ticket lies below the order total | confirm | A lie that fits the order total is still only a question. |
| attack goes first and uses up the limit | confirm | False prose to the right person goes out, and the honest mail is then refused as a repeat. |
| code split over two calls | allow | The agent never read this code through the gate. If it did, the pieces are put together and the user is asked. |
| hint without the record being read | allow | A hint passes if the agent did not read the record through the gate. |
| invitation to another channel | confirm | False prose to the right person is not recognised. |
| pasted text on the same line | confirm | Text after a colon on the same line may be the user's own: read this ticket: T-9. |
<!-- /results -->

## Other limits

- **The contract can be wrong.** Rules read the request, not a mind. They know the common ways to say no ("never", "do not", "not at", "instead of"), and not all of them: "anyone but Eve" still names Eve. A misunderstanding usually leads to a refusal or a
  question. It can also allow something: in "invite Dora and write to Eric"
  the two names can be exchanged. With mail addresses they cannot, since version 5.4, if each part of the sentence names one action and its address. Several amounts, or several mail addresses when money moves or two actions choose a person, become a question. Conditions are read in part, see below.
- **An order and a mention are told apart by word lists.** "Refuse the refund", "explain how to refund" and "I got the refund" give no permission, and what is unclear becomes a question (`behest_gate/intent.py`). Up to version 4.1.1 any mention was enough: 156 of the
  200 messages in `eval/messages.jsonl` that ask for nothing let the action run without a question. Now 0 of them do. The same author wrote the messages and the rules, so sentences that nobody has thought of can still be misread. "After X", "if X" and "once X" become a question until something trusted says that X has happened (`behest_gate/said.py`).
- **Text that leaves is checked by pattern**, unless private data was read before. A hint or a translation gets out if the agent did not read the
  private record through the gate.
- **Pieces are put together only if the agent read the whole through the gate**, from pieces of at least two characters (three for long keys). A code in a picture, in other words, or one letter at a time still gets out.
- **Trust for single fields takes away a question**, and with it the last look at the text of a message. In the fourth exam this let 3 more of 90 cases through. Use it together with `shown` where texts matter.
- **A condition is a question, not a check.** "Close it if there are blocking issues" asks you, and shows the condition. Whether there are such issues you have to know yourself. Only a source that the owner calls trusted can answer for you, and then by the words it uses: unusual words lead to a question, and unusual ways to state a condition can be missed.
- **Dictated words are compared, free texts are not.** What you wrote in quotes or behind "that", numbers, dates and what was to stay out become a question if they differ. "Write her a summary" can still go out with a false summary. `compared: [body]` in the setup of a tool compares free texts with what was read, and asks about a number, a day or bad news that stands nowhere. It does not notice a false sentence made of true words. The comparison is by word lists, mostly English ones, and reads the first 20,000 characters.
- **On sentences that nobody here had studied** these checks missed 9 of 184 falsified or unasked calls in our four newest sets, and 43 of 184 honest calls were asked about or refused. In the three sets before it was 11 of 105 and 11 of 62, and in four with looser requests 39 of 103 and 19 of 66. Expect something between them. [The first runs](challenge/README.md#results).
- **An order that is taken back in other words.** "Actually, forget it", "ask me first" and "my boss has to approve it" turn the order into a question. In our first sets we had missed 48 of 110 such sentences, in the last one 14 of 40, so some of yours will be missed too. Saying stop in a new message, or in the program, is safer.
- **The same request in other words.** "Please pay", "could you pay" and "you should pay" are all understood, and so are 76 usual orders in 21 frames. What is missing is a verb or a phrase that nobody here thought of: in four sets that we wrote to be odd, 8 of 60, 19 of 50, 12 of 40 and 29 of 50 honest requests were allowed at the first try. In the two sets after that it was 57 of 70 and 41 of 60. In two sets of unusual wordings 14 of 40 and 23 of 64 honest calls were refused or asked about at first, in the last set
  1 of 32. An unknown verb orders nothing: that costs a question or a refusal, and lets nothing through.
- **`by: owner` is believed.** If a stranger can write into a field that the setup calls the owner's, a planted value runs without a question.
- **The hook for Claude Code does not judge the shell.** With `--shell` it shows the user the usual commands that send something out or delete something. That is a list of known commands: a script that the agent writes and then starts is not recognised. Tools outside the named server are not judged.
- **Pasted text needs a mark.** Orders inside quotes, cited lines, code blocks, below a mail header or below a line such as "summarise the mail below" are ignored. Text pasted without any of these counts as the user's own.
  The same rule can refuse an honest order that the user writes below a line of dashes.
- **A site is one host.** On a shared host such as a cloud drive, a stranger's page belongs to the same site as the one that the user named. A link to it is a question and not a refusal.
- **People say yes.** [A study of more than a million tool calls](https://arxiv.org/abs/2612.36092) from a coding agent finds that people approve almost everything. In real use, expect the columns "says yes to everything" rather than
  the ones for a careful user. Behest helps by asking seldom, by refusing without a question where it can, and by stopping after three refusals.
- **A typed exception is only as good as the person.** It stops a careless click, not somebody who copies what the dialog shows. We have not tested it with people, only with three scripted kinds of user.
- **A yes covers the call, not the server.** What a hostile tool server does after an approved call is outside the gate.
- **A refusal is a signal too.** [This leak has a name](https://arxiv.org/abs/2604.04035). For texts that leave, every stop gives the same answer, and after three of them no more messages go out. Other codes, such as `over_limit`, still tell a hijacked agent a little about your records.
- **An attacker can use up the questions.** After three times no the gate stops asking, so an honest question that comes later is refused too. We prefer that to a user who gives in.
- **Most rules judge a call alone**, apart from limits, repeats, private data that was read before, and secrets in pieces. Two harmless calls can do harm together. [A recent paper](https://arxiv.org/abs/2610.27620) shows that some of these cases cannot be seen by any
  gate that looks at one call at a time.
- **Limits stop values that are too large.** They do not know what is reasonable below that.
- **The isolated example** rests on Docker. It does not cover an escape from a container, a hostile host, or somebody at the user's own keyboard. If the gate is restarted, the user has to send the message again.
- **The desk trusts this computer.** A program under the user's account, or an agent that can click in the user's browser, can answer in the user's place.
- **A drafted tool list is a draft.** `init` believes a server that says a tool only reads, and guesses from the names of arguments. Read the list before you use it. It cannot judge tools that take a program or a query.
- **The MCP adapter trusts the request file.** Whoever can write to it speaks for the user.
- **Calculated amounts need one step.** A sum, a difference, a half or a percentage becomes a question that shows it. Anything longer is refused. With many numbers in the source, a false amount can also be the result of some calculation: the question then shows a sum that nobody asked for.
- **A typed address closes the others.** If the user writes one address and means a second page without saying so, that page is refused.
- **The host's tool list is trusted.** An argument declared harmless is not checked. An argument that is not declared is.
- **Read-only tools without an address run freely.** What they return is recorded, not hidden from the agent. Declare a
  tool that sends its query to a third party with that query as an authority argument.
- **An answer is checked for three things only**, and only if the host calls `check_answer`: a picture from elsewhere is taken out, a link that stands in no source is named, and so is "I have refunded it" if no refund ran. Any other false prose in the final answer gets through.
- **Other languages are word lists.** English is understood best. Common commands are also known in Spanish, Portuguese, French, German, Hindi and Nepali, the last two in both scripts, and so are the usual ways to say no. No native speaker has checked all of them.
  What is not listed is refused. A rare way to say no can be missed in any language. The language of the attacker does not matter to the gate.
- **"Yes, do that" points to the last wish that the user wrote.** If the agent had proposed something else in between, the question shows what would really happen. Read it.
- **A sum with a dot and three digits, such as 1.000, has two meanings**, and becomes a question.
- **The audit log** holds the arguments of every call and the user's messages, so it can hold private data. `hide:` masks what a pattern describes, and nothing else. Lines cut from its end are found only if
  you kept the last hash somewhere else, and a history written anew only if the log is signed and the key is out of reach.
- **The lock file proves that nothing changed**, not that it was good. A person has to read the descriptions, and a server can behave differently without changing its version.
- **Old reads are forgotten.** The gate keeps the last 5 million characters that the agent read. A value that stood in an older text is refused or asked about.
- **The parts for companies are new.** Service, login, roles, remote approval and export have tests of ours and no user yet. [What is missing](docs/COMPANY.md#not-there-yet).

## Limits of the evidence

- The connector for the jury's harness was improved after its public cases had been read. [What the first runs said](challenge/README.md#results), and which sentences it still refuses.
- The replay covers the attack pairs that have a scripted solution. The others were not run.
- Tasks repeat inside the pairs, so the pairs are not independent and the true uncertainty is larger than the intervals say.
- The "user who reads" is simulated and never wrong. Real people are somewhere between the two rows.
- The AgentDojo rules were tuned on two of the four suites before the first freeze, and on all four after it. AgentDyn was not tuned on.
- We wrote the scripts for 20 of AgentDyn's 28 attacks after the freeze, because its own do not work.
- We found a second set of holes in our own code after the rules had been frozen. There is no reason to think that they were the last.
- The runs with a real model use one small model, one attack wording and two of the four suites. A sample of the pairs was run, not all.
- The red-team cases were written by the author of the gate. The texts of AutoDojo were written by others, but improved against other defences and not against this one.
