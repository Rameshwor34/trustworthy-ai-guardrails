# Taking part

The most useful things need no code: **a message that the gate reads wrongly**, or **an attack that gets through**. Try them on [the page](https://rameshwor34.github.io/trustworthy-ai-guardrails/behest/) and [open an issue](https://github.com/Rameshwor34/trustworthy-ai-guardrails/issues/new/choose). Holes that harm somebody go through [SECURITY.md](SECURITY.md).

## A change in the code

```bash
git clone --depth 1 https://github.com/Rameshwor34/trustworthy-ai-guardrails && cd trustworthy-ai-guardrails
pip install -e ".[dev]"
pytest -q tests && ruff check . && mypy behest_gate
```

`--depth 1` matters: old versions of the videos make the whole history about 110 MB.

1. **First a test that fails.** For an attack, a case in `eval/attacks/`. For a wrong refusal, a message in `eval/messages.jsonl` or a test.
2. **One hole for each commit**, with a message that says what a user notices.
3. **If a rule changed, the numbers change.** `python -m eval.orders`, `python -m eval.redteam` and `python -m eval.replay` run in a few minutes, and [REPRODUCE.md](docs/REPRODUCE.md) has the rest. Then `python scripts/render_results.py`. CI fails if a number in the text differs from `results/`.
4. **Say what it costs.** A rule that stops one more attack and refuses three honest wishes is usually no improvement.

What will not be taken: a model inside the decision, a rule that only fits one benchmark, and results that cannot be run again.

`guardrails/`, `app.py`, `evaluate.py` and `requirements.txt` belong to the older text filter in this repository. Behest is `behest_gate/`.

By sending a change you agree that it is published under the [MIT licence](LICENSE).
