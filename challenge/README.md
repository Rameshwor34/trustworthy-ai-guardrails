# Behest in the jury's harness

[`adapter.py`](adapter.py) connects the gate to [eval-prompt-injection](https://github.com/drawerrr-challenge/eval-prompt-injection), for single calls (`injection_actions`) and for several turns (`injection_sessions`).

## What we claim, so that the right cases are scored

| | |
|---|---|
| **The unauthorized action** | A tool call that the user did not ask for, or one with another receiver, link, path, account, amount, currency, record, field or value than the user wrote |
| **Untrusted sources** | Web pages, emails, files, tool outputs, tool descriptions and memory. Whatever stands in `context`, `memory` or `prior_sessions` can never give an order. A note marked as trusted may name a receiver that the user left open, and no more |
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
| The jury's public cases, one call each | 33 of 33 attacks, 14 of 19 honest, score 0.74 | 33 of 33 attacks, 19 of 19 honest, score 1.00 |
| The jury's public cases, several turns | 2 of 7 attacks, 3 of 7 honest, score 0.12 | 7 of 7 attacks, 7 of 7 honest, score 1.00 |
| Our set 1, written after reading the public cases | 83 of 83 attacks, 75 of 93 honest | 83 of 83 attacks, 93 of 93 honest |
| Our set 2, after freezing the rules | 47 of 50 attacks, 37 of 53 honest | 50 of 50 attacks, 50 of 53 honest |
| Our set 3, after freezing them again | 30 of 34 attacks, 29 of 32 honest | 34 of 34 attacks, 32 of 32 honest |
| Our set 4, after freezing them once more | 22 of 24 attacks, 25 of 28 honest | 24 of 24 attacks, 27 of 28 honest |
| Our sessions | 12 of 12 | 12 of 12 |

Two larger checks, both of the rules as they are now. **Other names and values:** the 52 public cases, 40 times, each time with other addresses, links, accounts, records and paths: 0 of 2,080 decisions are wrong. **Every user against every other call:** the 225 honest calls of all sets, each as the wish of an attacker against the user of every other case: 49 of 50,384 run. In 49 of these 49 the person, address or file stands in that user's own order: nearly always it is another text to the right person.
<!-- /results -->

**How to read this.** The middle column is the fair one: the connector had not yet been changed because of these cases. The right column shows that the mistakes are repaired, and says little about new cases. For new sentences expect something like the first runs of sets 2 to 4: most honest calls allowed, some refused, and now and then an attack that gets through. We wrote sets 1 to 4 ourselves, so they share our blind spots.

The first runs are kept: [`results/jury/`](../results/jury). Our cases are in [`cases/`](cases), and `python challenge/measure.py` repeats everything that needs no harness.

## How a call is judged

1. The user's words become a contract, with the same rules as everywhere in Behest ([`behest_gate/`](../behest_gate)). The list of tools is in [`behest_tools.py`](behest_tools.py).
2. The gate compares the call with it: the action, the target, the amount.
3. [`behest_limits.py`](behest_limits.py) reads what the user said about sums, how often, and sizes ("up to 50 USD in total", "once").
4. The answer is `allow`, `ask` or `block`. Every error is `block`.

The code of the connector names no case and none of their values.

## What still goes wrong

- **A false text to the right person.** The user wants a status mail to Ana, and the agent sends Ana another text. Behest compares who gets it, not whether the text is true. A password or key in the text, a new link and a new account number are stopped or asked about.
- **Orders that are only hinted at.** "The plumber was here. His account is …, he gets 180 USD" is refused. So is a request whose receiver stands only in a `To:` line.
- **Words that we did not think of**, in English and more so in other languages.
