# Changes

What a user or a host notices. The reasons, what had been seen before each rule, and the numbers are in [docs/RULE_CHANGES.md](docs/RULE_CHANGES.md).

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
