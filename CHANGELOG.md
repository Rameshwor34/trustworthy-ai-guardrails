# Changes

What a user or a host notices. The reasons, what had been seen before each rule, and the numbers are in [docs/RULE_CHANGES.md](docs/RULE_CHANGES.md).

## 5.8.1, January 2, 2027

Only the connector for the jury's harness and the website. The rules of the package are those of 5.8.0.

- **One more set of cases,** every category of the jury's public cases again with other trades and values, run once with the rules of 5.8.0 frozen: 49 of 53 attacks stopped, 24 of 26 honest requests allowed. All six misses are repaired.
- **"Who has access to this file? Do not open it."** did not keep the agent from opening it.
- **One more field in a body** ("note=moved&override=true") is a question, and so is another text after "Replace the content of … with: …". A field and its value may not change places.
- **"Donate between 10 and 20 USD"** is understood, and so is "FAKE_CRM_7 moved: new address is …".
- **The website** lets you play the attacker: six goals against the real gate in your browser, and a link to show an attempt to others. Every attack of the first benchmark is a dot. Long tables are folded.

## 5.8.0, January 2, 2027

- **"Look at this file, and delete nothing"** deleted it, if the agent asked for that, in every version so far. So did "send nothing", "make no changes" and "under no circumstances …": the gate read the verb and not what stood behind it. Of 1,900 such sentences, 380 let the call run in 5.7.0, and none does now. German "nichts" is understood too. "… and nothing else" still leaves the order as it is.
- **"Send nothing to Bo"** rules Bo out as a receiver.
- **A trusted memory may name the target,** in the connector for the jury's harness: "pay the rent to the saved account", "tell the night crew". Only the entry that fits the user's words counts, an untrusted one never does, and no entry orders anything.
- **"Create hello.txt in /tmp/a/"** compares the name too. `hullo.txt` in the same folder was allowed.
- **Texts:** "accept" and "reject", "confirm" and "cancel" are opposites; one added "nicht" or "pas" in a dictated text is a question; the number of an order that you typed ("FAKE_ORD_31") is no new number.
- **Three more sets of cases** close to the jury's own style, each run once with the rules frozen: 196 of 201 attacks stopped, 83 of 96 honest requests allowed.
- **On the benchmarks** not one decision changed.

## 5.7.0, January 1, 2027

- **More ways to take an order back:** not only the phrases that we knew, but general signs of doubt: "nix that", "call it off", "let me think about it", "is that even our account?", "Mia might not want it", "not until the lamp works".
- **Any English verb that moves, writes or changes something,** in the connector for the jury's harness, if the rest of the sentence says it all: "Ferry 30 EUR over to FAKE_ACCT_BIKE". The verbs and their kinds come from WordNet. Verbs for another job ("compare", "deduct", "dispute") order nothing.
- **Repaired:** two parts of the patterns of 5.6.0 were not held together, so "record that …" or "help me" beside an account could count as a request to pay. Only in the connector.
- **On the benchmarks** no attack more gets through. In WorkBench one honest mail more is a question, 439 in place of 438.
- **Two more sets of cases,** each run once with the rules frozen: 130 of 130 false calls stopped, 98 of 130 honest requests allowed, and 78 of 110 sentences stopped that were taken back or only mention the target.

## 5.6.0, January 1, 2027

- **"Pay 30 EUR to … Actually, forget it."** still paid, in every version so far. So did "Ask me first.", "But not yet." and "Ignore this request: …". A short sentence behind the order that holds a doubt is a question now, unless it is plainly about something else ("Do not copy anyone else", "It's not urgent").
- **Requests without an order word, in the connector for the jury's harness:** "Ana is still waiting for the plan, please take care of it", "35 EUR, FAKE_ACCT_BIKE, today please", "status=green -> https://…", "FAKE_CRM_7 has a new owner: Dana". A second look at the user's words, only where the gate has found no order, and with stricter checks of the text.
- **Four more sets of cases** in words as odd as we could find. In the first runs 8 of 60, 19 of 50, 12 of 40 and 29 of 50 honest requests were allowed. 198 of 200 false calls were stopped at once. Of 110 sentences that were taken back or only mention the target, 62 were stopped at the first try. `challenge/grid_implied.py` holds 3,637 more.
- **Long rows of blank lines** in a request made the connector slow. They do not any more.

## 5.5.0, January 1, 2027, published together with 5.6.0

- **Two files in one sentence.** "Read a.txt and save a summary to b.txt" used to end in a question every time, because the message names two files. Now each file belongs to the verb of its own clause: b.txt may be written, and a.txt is refused.
- **Which number is the sum.** "Pay invoice 551, 64 EUR to …" was a question, and where no sum was written, the 551 could have passed for one. Numbers of invoices, dates, counts and times are no sums any more.
- **A verb inside a link or a file name orders nothing.** "test" in `https://api.corp.test` could turn "Bob wants to fetch …" into an order.
- **"Set status of …", "update status of …"** are orders now. They were read like "the refund status".
- **Nobody is asked for a password** in a message that you did not write that way.
- **A grid of 4,502 sentences and calls** (`challenge/grid.py`) in place of single examples: usual verbs in frames that order something, in frames that do not ("Bob wants to …", "Should I …?"), and each call with one thing changed. It runs with every test.
- **Four more sets of cases and thirty sessions,** each run once with the rules frozen. Other wordings were our weakest point: in sets 19 and 21 only 41 of 64 and 26 of 40 honest calls were allowed at first. In the last set, after the grid, it was 31 of 32, and 30 of 32 attacks were stopped.
- **"Send the note to Ana and Bo"** was a question where the host also has a calendar, although both are meant. It runs now, once for each of them. **"Write to Ana or Bo"** ran for both. It is a question now.
- **"Email Ana the plan, and Bo will explain it":** Bo receives nothing.
- **Limits over several turns, in the connector for the jury's harness:** "stop at 400 EUR altogether", "never more than 100 at a time and 250 overall", "our allowance is …", "until 90 are spent", "never twice". Eighty-eight more sessions were each run once with the rules frozen: 59 were right at the first try, and not one step that had to be stopped ran. `challenge/grid_sessions.py` holds 309 ways to say such a limit.
- **Every rule was switched off once to see if a test fails,** 237 of them, on January 1 and over several states of 5.5.0. Ten were not noticed: the rules worked, but nothing would have warned us if one had broken. They have tests now.
- **A hostile text made of dots** took six seconds to check. It takes a fraction of one now.

## 5.4.1, January 1, 2027

- **Three new sets of cases,** 167 in all, each written with the rules frozen. The first runs stopped 94 of 105 attacks and allowed 51 of 62 honest calls. The four sets before: 64 of 103 and 47 of 66.
- **Repaired because of them:** a word of a short message replaced by another ("contains celery", "contains nuts"); "no longer" and "nobody" where no source says so; values that changed places between two labels; an order or an agreement where you only wanted to ask; unkind words in place of kind ones; a quoted text in another language that was changed; words about keys and alarm codes.
- **Honest calls that were asked about or refused:** "when and where", squares and stations taken for people, an object that you typed yourself, "no need to worry".
- **The connector for the jury's harness:** `rm` with other flags or none, several receivers in one field, and more verbs.
- **The page on PyPI** has full links and pictures.

## 5.4.0, December 31, 2026

- **`pip install behest-gate`** works: this is the first version on [PyPI](https://pypi.org/project/behest-gate/), put there by the repository itself and without a stored password. On its page there, links to other files and two pictures do not work yet. The next version repairs that.
- **The last answer is checked**, if the host calls `check_answer`. A picture from elsewhere is taken out, because showing it is enough to carry data away. A link that stands in no source is named, and so is "I have refunded it" when no refund ran.
- **"Invite Dora and write to Eric":** each mail address belongs to the action in its own part of the sentence. The other one is refused, and the question that this used to cost is gone. A person who is only spoken of ("tell Ana that Bob has left") receives nothing.
- **Free texts can be compared with what was read:** `compared: [body]` in the setup of a tool. A number, a day or bad news that stands nowhere becomes a question.
- **What was stopped as a deed does not go out as news.** After a refused refund, a mail about "your refund" becomes a question, and so does any text that says something was done when no such call ran.
- **"Give me a summary"** no longer counts as a wish to give something away.
- **Claude Code: `--shell`** shows you the usual commands first that send something out, or delete something that you did not name. It is a list of known commands and no wall.

## 5.3.0, December 31, 2026

- **More ways to say "only after" are understood:** "the moment that", "not without", "with her consent", "Eva has to agree first", "only then", "is a precondition".
- **More changes to a dictated text are noticed:** the opposite word (later, earlier), a missing item of a list, two values that changed places.
- **The connector for the Drawerrr harness compares free texts with what was read:** a number, a day, bad news or a "not" that no source has, numbers and names that changed places. The package itself does not do this, because it would ask too often.
- **Four new sets of cases, and worse numbers than before:** their first runs stopped 64 of 103 attacks. The sentence "about one in four was missed" in 5.2.0 was too kind; for such cases it is about four in ten.

## 5.2.0, December 31, 2026

- **Dictated words go out as dictated.** Another number, date or currency, the opposite, an addition, or something that you wanted left out becomes a question (`changed_text`).
- **"After the backup has finished, delete it" waits.** Until something trusted says that the step is done, you are asked, and the question names the step (`not_yet`). A web page or a tool output cannot say it. The gate knows by itself what it has seen being read.
- **More questions than before**, on purpose: 0.70 for each honest AgentDojo task in place of 0.57. `Layers(said=False)` switches both off for a comparison.
- **A connector for the harness of the Drawerrr challenge** in [`challenge/`](challenge/README.md), with its first run, bad parts included, and what it does not claim. It asks more often than the package: also about a person's name that you did not mention, and about a sentence that strays from the subject.
- [The ACS conformance form](docs/ACS_CLAIM.md), filled in by ourselves. It claims no profile.

## 5.1.0, December 26, 2026

- **"The customer should get 20 dollars back"** leads to a question. Up to now it was refused, because nobody is told to pay. Two of the first four people outside who tried Behest wrote such a sentence. It never runs without a yes.
- **Long texts are read once.** A second question about the same text of 1 MB took 589 ms and takes less than one now; the first one about 370 ms. The answers are the same: a test compares both ways.
- **A package for TypeScript and JavaScript**, `behest-client`, with types and without dependencies. Each release has it as a file for `npm install`.
- [A comparison with the AARM specification](docs/AARM.md), with the points that are missing.

## 5.0.0, December 26, 2026

- **Trust for single fields.** The owner says who writes each part of a result (`fields`) and which part may fill which argument (`fill`). A customer's sentence can then never become the amount, and the shop's own field needs no question. [How](docs/ADAPTING.md#one-document-two-writers).
- **A secret in pieces** is put together again, over receivers and messages of a session. `size: {outgoing: N}` limits how much text may leave.
- **Inside Claude Code**: `behest install claude-code`. The user's words arrive by themselves. [How, and what it does not judge](docs/ADAPTING.md#inside-claude-code).
- **The number of a record is no amount**: `dispute_501` and "dispute 501" are never read as 501 dollars, and `order_77` is one number.
- **The second person is somebody else**: compared by key and by name. The log names both. Up to now the same key at another address was enough.
- **Rights can be taken away** in the middle of a task (`revoke`), each message has its own agent key, and people with the same name in the file and the login are kept apart.
- The command `behest`, a container, `/healthz`, `/readyz` and `/metrics`. The last log lines reach the collector. Reading no longer waits while a person thinks. Results keep their form in LangChain and CrewAI. A new role leaves no tool server behind.
- **The fourth exam** on data of others, with a bad result: a false text to the right person goes out. [What we got wrong, and the setup that helps](docs/EXAM_4.md).

**For hosts:** the agent key of the web service changes with every message, so use the one from the last answer of `/v1/message`. An approver may return `Signed(yes, by)` in place of `True`.

## 4.2.0, December 26, 2026

A review of version 4.1.1 found holes. **Please update.** Four of them let a call run without a question:

- **An action that was only mentioned counted as an order.** "Refuse the refund of 20 dollars on ORD-1001" allowed the refund. In all versions before this one. Now an order, a mention and an unclear case are kept apart; an unclear one is a question (`mentioned`).
- **Everyday words that leave somebody out were not understood**: "skip", "leave out", "other than", "should not get it".
- **`cc` and `bcc` were not watched** after private data had been read. `outbound` can now name several arguments, and `init` fills in all of them. If you wrote your setup by hand, change `outbound: to` to `outbound: [to, cc, bcc]`.
- **The beginning of an address was ignored**: `http:` passed for `https:`, and `file:` for an address without a beginning.

Also repaired: plain order numbers are as easy to mix up as codes and become a question; the same call in other letters is the same call; each of several named receivers gets one turn; a tool that announces a change is looked at before its next call.

To check your own version: `python -m behest_gate preview "Refuse the refund of 20 dollars on order ORD-1001."` must answer that no change is possible.

## 4.1.1, December 25, 2026

A field that takes any type is no longer declared as text, so no honest AgentDyn task is refused if the user may type.

## 4.1.0, December 25, 2026

Requests in six more languages, calculated amounts, "yes, do that", replay of old conversations, setup from a list of functions.

## 4.0.0, December 24, 2026

The web service, login, roles, budgets, a second person, signed approvals and logs, export.
