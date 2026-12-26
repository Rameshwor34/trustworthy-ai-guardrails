# Behest for TypeScript and JavaScript

The agent may do only what the user asked for. This package talks to the [Behest](https://github.com/Rameshwor34/trustworthy-ai-guardrails) service on the same computer. It has no dependencies and works with Node 18 or newer, Deno and Bun.

```bash
pip install "git+https://github.com/Rameshwor34/trustworthy-ai-guardrails"
python -m behest_gate serve tools.yaml access.yaml     # how to write the two files: docs/COMPANY.md
```

```ts
import { Person, Blocked } from "behest-client";

const user = new Person("http://127.0.0.1:8787", personKey);          // keep this object away from the agent
const agent = await user.says("Refund 20 dollars on order ORD-1001."); // exactly what the user typed
const refund = agent.guard("issue_refund", (a: { order_id: string; amount: number }) => shop.refund(a));

await refund({ order_id: "ORD-1001", amount: 20 });   // runs
await refund({ order_id: "ORD-1001", amount: 79.99 }); // throws Blocked; its text is safe to show to the model
```

`guard` takes a tool's name and its function and gives back a function with the same arguments, so it fits wherever a library wants a function to run, such as `execute` of a tool in the Vercel AI SDK. We have not tested it inside that library.

Some calls wait for the user. Show `user.questions()` and pass the answer on with `user.answer(id, true)`. If Behest cannot be reached, the tool does not run.
