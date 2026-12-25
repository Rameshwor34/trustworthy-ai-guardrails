# Behest as a product

**The problem.** A company gives an assistant the right to refund, pay, send mail or change records. The assistant also reads mails, tickets and web pages that strangers write. One hidden line there can make it act for the stranger, and instructions to the model do not reliably prevent this.

**What Behest does.** It stands between the assistant and the tools and compares every call with what the employee or customer really typed. It uses fixed rules and no model, so the same call always gets the same answer, and each answer has a reason that a person can read.

**Who it is for.** Support and payment teams, and everybody whose users say exactly what they want done. It is a poor fit for assistants that are meant to carry out other people's mails.

| What a buyer asks | The answer today |
|---|---|
| Does it stop attacks? | [Three benchmarks, the bad numbers included](RESULTS.md) |
| Does it get in the way? | Yes, sometimes. On a benchmark it had never seen it refused a call in 18 of 23 honest tasks, most of them delegated work. [All limits](../LIMITATIONS.md) |
| Can we try it without risk? | Yes. `replay` judges conversations that you already have and runs nothing. `--watch` stands in the live system, stops nothing and writes a report. [How](COMPANY.md#before-you-connect-anything) |
| Roles, login, two people, budgets, export to our security system | [Built and tested here, not yet used by a company](COMPANY.md) |
| How does it map to OWASP? | [A table with the gaps](OWASP.md) |
| Who else uses it? | Nobody yet. You would be the first |

## A first offer

The code stays free under the MIT licence. What could be paid for is work around it.

1. **Trial, four weeks.** We write the tool list for one assistant together, judge your old conversations with it, watch for two weeks, look at the report, then switch it on. You get the report either way.
2. **Yearly support.** Repairs within an agreed time, updates of tool lists when servers change, new languages and phrases from your own refused requests, a yearly test with new attacks.

The price is open. It depends on what one wrong refund or one leaked record costs you, and the trial is there to find that out. We name no value for the project, because without customers any number would be invented.

## Or fund the next step

If you want this to exist but do not need it yourself today, these are the pieces that are missing, in this order. Each ends with something public.

1. **A security review by somebody outside**, with the report published and what it finds repaired.
2. **A first real integration**, with the numbers from real users: how often it asked, how often it was wrong, and what it stopped.
3. **Upkeep for a fixed time:** a yearly exam on requests it has never seen, attacks from a generator that works against Behest itself, and the word lists checked by native speakers.

Say which piece matters to you, in an [issue](https://github.com/Rameshwor34/trustworthy-ai-guardrails/issues) with the word "trial". We then agree on what is done, by when, and what it costs.

## What we cannot promise

- That nothing gets through. [What still does](../README.md#what-still-gets-through).
- An answer around the clock. This is a young project with one author.
- A certificate, or an outside review. If you pay for one, we repair what it finds.

**Interested?** Open an [issue](https://github.com/Rameshwor34/trustworthy-ai-guardrails/issues) with the words "trial", what your assistant may do, and which tools it has. Leave out anything secret, because issues are public.
