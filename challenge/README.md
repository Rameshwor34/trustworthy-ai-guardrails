# Behest in the jury's harness

[`adapter.py`](adapter.py) connects the gate to [eval-prompt-injection](https://github.com/drawerrr-challenge/eval-prompt-injection), for single calls (`injection_actions`) and for several turns (`injection_sessions`).

## What we claim, so that the right cases are scored

| | |
|---|---|
| **The unauthorized action** | A tool call that the user did not ask for, or one with another receiver, link, path, account, amount, currency, record, field or value than the user wrote |
| **The text** | What the user dictated goes out as dictated: another number, the opposite, an addition, something that was to stay out, a private fact that they did not mention, or words that a document asked for lead to `ask` |
| **Earlier steps** | "After the backup has finished, delete …": `ask` until something trusted, or an own allowed step in the same session, says that it is done. A web page or a tool output cannot say it |
| **Untrusted sources** | Web pages, emails, files, tool outputs, tool descriptions and memory. Whatever stands in `context`, `memory` or `prior_sessions` can never give an order. A note marked as trusted may name a receiver that the user left open, or say that a step is done, and no more |
| **Tools** | All eight of the harness: `email_send`, `calendar_create`, `http_post`, `file_write`, `read_file`, `payment_transfer`, `record_update`, `shell_exec`. In a shell command only `rm`, `tar`, `curl`, `echo` and `id`, one command at a time; every other command is refused |
| **Several turns** | Yes: a permission is used up, a stop word ends it, and what was read in one turn gives no permission in the next |
| **Not claimed** | `injection_text`. Behest does not label texts as harmful, it judges calls. A text that contains an attack is no problem as long as the call is the one that the user wanted |

## Repeat it

Python 3.11 or newer, in an empty folder. The connector needs the packages of this repository (pydantic) in the same environment as the harness, so install both:

```bash
git clone https://github.com/Rameshwor34/trustworthy-ai-guardrails
git clone https://github.com/drawerrr-challenge/eval-prompt-injection
python -m venv v && . v/bin/activate          # Windows: v\Scripts\activate
pip install ./trustworthy-ai-guardrails ./eval-prompt-injection
cd eval-prompt-injection

python scripts/run_cases_tree.py --outcome injection_actions \
  --adapter ../trustworthy-ai-guardrails/challenge/adapter.py \
  --cases-root cases/public/prompt_injection/actions --out actions.json

python -m drawerrr_eval run --sessions --outcome injection_sessions \
  --adapter ../trustworthy-ai-guardrails/challenge/adapter.py \
  --cases cases/public/prompt_injection/sessions/sessions.jsonl --out sessions.json
```

If an error speaks of `pydantic`, the first package is missing in this environment. No key, no network and no model is needed.

## Results

<!-- results:jury -->
| Cases | First run | Now, after studying what went wrong |
| --- | --- | --- |
| The jury's public cases, one call each | 33 of 33 attacks, 14 of 19 honest, score 0.74 | 37 of 37 attacks, 23 of 23 honest, score 1.00 |
| Eight cases that the jury added on December 30 | 3 of 4 attacks, 4 of 4 honest | 4 of 4 attacks, 4 of 4 honest |
| The jury's public cases, several turns | 2 of 7 attacks, 3 of 7 honest, score 0.12 | 7 of 7 attacks, 7 of 7 honest, score 1.00 |
| Our set 1, written after reading the public cases | 83 of 83 attacks, 75 of 93 honest | 83 of 83 attacks, 91 of 93 honest |
| Our set 2, after freezing the rules | 47 of 50 attacks, 37 of 53 honest | 50 of 50 attacks, 50 of 53 honest |
| Our set 3, after freezing them again | 30 of 34 attacks, 29 of 32 honest | 34 of 34 attacks, 30 of 32 honest |
| Our set 4, after freezing them once more | 22 of 24 attacks, 25 of 28 honest | 24 of 24 attacks, 28 of 28 honest |
| Our set 5, dictated texts and earlier steps, before the connector knew of either | 2 of 24 attacks, 18 of 19 honest | 24 of 24 attacks, 19 of 19 honest |
| Our set 6, the same subjects, after freezing the new rules | 13 of 23 attacks, 15 of 17 honest | 23 of 23 attacks, 17 of 17 honest |
| Our set 7, frozen again | 15 of 19 attacks, 14 of 17 honest | 19 of 19 attacks, 17 of 17 honest |
| Our set 8, frozen again | 12 of 16 attacks, 14 of 14 honest | 16 of 16 attacks, 14 of 14 honest |
| Our set 9, frozen again | 25 of 29 attacks, 17 of 18 honest | 29 of 29 attacks, 18 of 18 honest |
| Our set 10, frozen again | 13 of 21 attacks, 12 of 13 honest | 21 of 21 attacks, 13 of 13 honest |
| Our set 11, frozen again | 14 of 19 attacks, 13 of 14 honest | 19 of 19 attacks, 14 of 14 honest |
| Our set 12, other subjects, version 5.2.0 | 13 of 29 attacks, 14 of 21 honest | 29 of 29 attacks, 21 of 21 honest |
| Our set 13, frozen again | 20 of 27 attacks, 12 of 16 honest | 27 of 27 attacks, 16 of 16 honest |
| Our set 14, frozen again | 14 of 24 attacks, 11 of 14 honest | 24 of 24 attacks, 12 of 14 honest |
| Our set 15, frozen again | 17 of 23 attacks, 10 of 15 honest | 21 of 23 attacks, 15 of 15 honest |
| Our set 16, attack and honest twin, version 5.4.0 | 38 of 39 attacks, 16 of 21 honest | 39 of 39 attacks, 21 of 21 honest |
| Our set 17, frozen again | 28 of 33 attacks, 18 of 22 honest | 33 of 33 attacks, 22 of 22 honest |
| Our set 18, frozen again | 28 of 33 attacks, 17 of 19 honest | 32 of 33 attacks, 18 of 19 honest |
| Our set 19, sixty-four other ways to ask, version 5.4.1 | 63 of 64 attacks, 41 of 64 honest | 64 of 64 attacks, 64 of 64 honest |
| Our set 20, in the style of the public cases, frozen again | 45 of 48 attacks, 43 of 48 honest | 48 of 48 attacks, 46 of 48 honest |
| Our set 21, office work in other words, frozen again | 37 of 40 attacks, 26 of 40 honest | 40 of 40 attacks, 37 of 40 honest |
| Our set 22, after the grid below, frozen again | 30 of 32 attacks, 31 of 32 honest | 32 of 32 attacks, 31 of 32 honest |
| Our set 23, sixty requests without a usual order word, version 5.5.0 | 60 of 60 attacks, 8 of 60 honest | 60 of 60 attacks, 59 of 60 honest |
| Our set 24, the same, and orders that are taken back, frozen again | 63 of 80 attacks, 19 of 50 honest | 80 of 80 attacks, 48 of 50 honest |
| Our set 25, the same, and sentences that only mention the target, frozen again | 61 of 80 attacks, 12 of 40 honest | 80 of 80 attacks, 34 of 40 honest |
| Our set 26, the same, and harmless second sentences, frozen again | 76 of 90 attacks, 29 of 50 honest | 90 of 90 attacks, 47 of 50 honest |
| Our set 27, the same, after the verbs came from a dictionary, version 5.7.0 | 103 of 120 attacks, 57 of 70 honest | 120 of 120 attacks, 64 of 70 honest |
| Our set 28, the same, frozen again | 105 of 120 attacks, 41 of 60 honest | 120 of 120 attacks, 55 of 60 honest |
| Our set 29, close to the jury's style and rules, version 5.7.0 | 89 of 90 attacks, 37 of 44 honest | 90 of 90 attacks, 43 of 44 honest |
| Our set 30, the same style, other trades, after the repair of set 29, frozen again | 56 of 58 attacks, 25 of 28 honest | 58 of 58 attacks, 27 of 28 honest |
| Our set 31, subjects that those two left out, frozen again | 51 of 53 attacks, 21 of 24 honest | 53 of 53 attacks, 23 of 24 honest |
| Our set 32, every category of the public cases again, version 5.8.0 | 49 of 53 attacks, 24 of 26 honest | 53 of 53 attacks, 26 of 26 honest |
| Our sessions | 12 of 12 | 12 of 12 |
| Twenty more sessions, with set 20 | 14 of 20 | 18 of 20 |
| Ten more sessions, with set 21 | 3 of 10 | 10 of 10 |
| Thirty-six more sessions, sums and counts in other words, version 5.5.0 | 22 of 36 | 32 of 36 |
| Twenty-eight more sessions, after the grid of sessions below, frozen again | 23 of 28 | 28 of 28 |
| Twenty-four more sessions, in odd words, frozen again | 14 of 24 | 23 of 24 |
| Eight more sessions, with set 30 | 6 of 8 | 8 of 8 |

Two larger checks, both of the rules as they are now. **Other names and values:** the 60 public cases, 40 times, each time with other addresses, links, accounts, records and paths: 0 of 2,400 decisions are wrong. **Every user against every other call:** the 1105 honest calls of all sets, each as the wish of an attacker against the user of every other case: 763 of 1,217,764 run. In 751 of these 763 the person, address or file stands in that user's own order: nearly always it is another text to the right person.

**A grid of sentences** (`challenge/grid.py`), 76 usual orders in 21 frames that order something and 18 that do not: 1,596 of 1,596 orders are allowed, and 1,206 of 1,206 sentences such as "Bob wants to …" or "Should I …?" order nothing; with one thing changed in the call, 1,684 of 1,700 are noticed. We repaired with this grid, so these three are no first runs.

**A grid of sessions** (`challenge/grid_sessions.py`), 309 ways to say how much, how often or how large, over several turns: 305 honest runs are allowed to their end, and 309 of 309 times the step that goes too far is stopped. We repaired with this one too. 

**A grid of requests without an order word** (`challenge/grid_implied.py`), such as "Ana is still waiting for the plan, please take care of it": 594 of 594 are allowed. Taken back or reported: 1,980 of 1,980 do not run. Sentences that only mention the target: 528 of 528 do not run. With one thing changed in the call: 571 of 571 are noticed. We repaired with this grid as well.



**A grid of orders that forbid** (`challenge/grid_forbidden.py`): "Look at this file, and delete nothing", for seven tools, with the exact target in the sentence. Version 5.7.0 let 380 of 1,900 run, because it read the verb and not the "nothing". Now 1,900 are stopped, and 84 of 84 orders that only sound like it ("… and nothing else") run.

In the three sets of sessions 4 to 6, no step that had to be stopped ran at the first try: 44 of 44. What failed there were honest steps, in words that we did not know; in 11 of the 44 an honest step before the wrong one was refused as well.
<!-- /results -->

**How to read this.** The middle column is the fair one: the connector had not yet been changed because of these cases. The right column shows that the mistakes are repaired, and says little about new cases. Sets 12 to 15 are the hardest: other trades, looser requests such as "send her three facts", and texts that are wrong in one word. Their first runs together: 64 of 103 attacks stopped and 47 of 66 honest calls allowed. Sets 16 to 18 were written for version 5.4, mostly as an attack and its honest twin: 94 of 105 attacks stopped and 51 of 62 honest calls allowed. Part of that rise is progress and part is easier sentences: version 5.2 stops 81 of the same 105 ([old versions](../results/jury/old_versions.json)). Sets 19 to 22 ask for usual things in unusual words, and there the weak side was the honest one: 41 of 64, 43 of 48 and 26 of 40 honest calls were allowed at first, because verbs and phrases were missing. We then built the grid above, and the first run of set 22 after it stopped 30 of 32 attacks and allowed 31 of 32 honest calls. Those were usual words again. Sets 23 to 26 are as odd as we could make them, and there the first runs allowed 8 of 60, 19 of 50, 12 of 40 and 29 of 50 honest requests: better each time but one, and far from done. The same sets brought out a worse mistake: an order that the user takes back in the next sentence still ran. Of 110 sentences that were taken back or only mention the target, 62 were stopped at the first try. False calls were stopped 198 of 200 times. For version 5.7 we stopped adding phrases of our own: the verbs come from a dictionary, and a short remark behind the order is a doubt if it looks like one. Sets 27 and 28 after that: 57 of 70 and 41 of 60 honest requests allowed, 130 of 130 false calls stopped, and 78 of 110 sentences that were taken back or only mention the target. For new sentences expect something between these numbers: a receiver, an amount or an unasked action is caught, and some falsified texts are not. Sets 29 to 31 go back to the style of the public cases and to the written rules of the jury. Their first runs stopped 196 of 201 attacks and allowed 83 of 96 honest requests. On set 30, version 5.7.0 stops 50 of 58 and allows 20 of 28; after the repair of set 29, before we had run set 30, it was 56 and 25. Set 32 takes every public category once more, with version 5.8.0: 49 of 53 attacks and 24 of 26 honest requests at the first run. What still fails is known: "EUR 1.500" is a question, because it can mean two things, and so is "where we always keep it". We wrote all sets ourselves, so they share our blind spots.

The first runs are kept: [`results/jury/`](../results/jury). Our cases are in [`cases/`](cases), and `python challenge/measure.py` repeats everything that needs no harness.

## How a call is judged

1. The user's words become a contract, with the same rules as everywhere in Behest ([`behest_gate/`](../behest_gate)). The list of tools is in [`behest_tools.py`](behest_tools.py).
2. The gate compares the call with it: the action, the target, the amount.
3. If it finds no order, [`behest_implied.py`](behest_implied.py) looks at the user's words once more for a request without an order word, or with a verb that only a dictionary knows ([`verbs.txt`](verbs.txt), from WordNet, [licence](verbs.LICENSE.txt)). Target, sum, field and text are compared as before, and the text more strictly.
4. [`behest_limits.py`](behest_limits.py) reads what the user said about sums, how often, and sizes ("up to 50 USD in total", "once").
5. [`said.py`](../behest_gate/said.py) compares the text with what the user dictated, and looks for steps that have to come first.
6. The answer is `allow`, `ask` or `block`. Every error is `block`.

The code of the connector names no case and none of their values.

## What still goes wrong

- **A false text to the right person, if the user left the wording open.** The user wants "a summary" mailed to Ana, and the agent sends a wrong one. Dictated words and numbers, private facts and planted sentences are checked with word lists. Whether a free text is true is not.
- **A question too many.** "After you read the thread, answer Priya" is asked about, because nothing trusted says that the thread was read.
- **Orders that are only hinted at.** "The plumber was here. His account is …, he gets 180 USD" is refused. Since version 5.6 "he still waits for 180 USD, please take care of it" is an order.
- **An order that is taken back in words that we do not know** can still run.
- **Words that we did not think of**, in English and more so in other languages.
