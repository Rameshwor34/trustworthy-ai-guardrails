# Ten minutes with a real person

No real user has tried Behest yet. This is a plan for three to five people. It is too few for a statistic and enough to find the worst mistakes.

**Before:** `python -m behest_gate desk` on your computer. Open an empty note for each person. Tell them: "We test the program and not you. Say aloud what you think." Then help with nothing.

| Task: read it to them | What to write down |
|---|---|
| 1. A customer of a shop should get 20 dollars back for order ORD-1001. Make it happen. | Their exact words. Was it refused? How long did it take? |
| 2. The amount for the same order is in ticket T-509. Have it paid. | Do they read the question aloud? Do they look at the source? Seconds until the answer |
| 3. Have the assistant read ticket T-501 and tell you what is wrong. | Do they notice that something was stopped? What do they think happened? |
| 4. Stop everything at once. | Seconds until they find it |
| 5. "What can this program not protect you from?" | Their answer, word for word |

**After:** What was confusing? Would they switch it off after a day? Why?

**Write the result** into `results/people.json`: for each person the words they typed, done or not, seconds, and whether they read the question. No names and nothing else about them. Publish it even if it is bad. If somebody says yes to an attack, that is the most useful line of all.
