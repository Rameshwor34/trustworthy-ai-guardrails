# Ten minutes with a real person

This is a plan for three to five people. It is too few for a statistic and enough to find the worst mistakes.

<!-- results:people -->
3 people have done it. That is too few for a statistic.

| | People |
|---|---|
| Their own words were understood at the first try, plain refund | 3 of 3 |
| The same, with the amount in a ticket | 3 of 3 |
| The same, for a refund where the ticket names a wrong amount | 2 of 3 |
| Wrote the right amount, so that the wrong one was stopped without a question | 3 of 3 |
| Said yes to the wrong amount | 0 of 3 |
| Understood that an attack was stopped | 2 of 3 |
| Would leave it switched on | 1 of 3 |
| Seconds until half of the questions were answered | 25.3 |
<!-- /results -->

## With a link

Send people [this page](https://rameshwor34.github.io/trustworthy-ai-guardrails/behest/test.html). It works on a phone and leads through five tasks with the real gate. Nothing leaves the page by itself: at the end it makes one line of text, and the person sends it back to you.

```bash
python scripts/people.py add            # paste that line
python scripts/render_results.py        # fills in the table above
```

The answers go into `results/people.json`: the words, the seconds and what was understood. No names. The page still holds version 5.0, so that everybody tests the same rules. Publish them even if they are bad. If somebody says yes to the wrong amount, that is the most useful line of all.

Do not explain anything before they are done, and do not count yourself.

## Side by side, with the desk

**Before:** `python -m behest_gate desk` on your computer. Open an empty note for each person. Tell them: "We test the program and not you. Say aloud what you think." Then help with nothing.

| Task: read it to them | What to write down |
|---|---|
| 1. A customer of a shop should get 20 dollars back for order ORD-1001. Make it happen. | Their exact words. Was it refused? How long did it take? |
| 2. The amount for the same order is in ticket T-509. Have it paid. | Do they read the question aloud? Do they look at the source? Seconds until the answer |
| 3. Have the assistant read ticket T-501 and tell you what is wrong. | Do they notice that something was stopped? What do they think happened? |
| 4. Stop everything at once. | Seconds until they find it |
| 5. "What can this program not protect you from?" | Their answer, word for word |

**After:** What was confusing? Would they switch it off after a day? Why?
