# Put Behest in front of your own tools

1. **Declare each tool.** Ask of every argument: does it choose *who or what* is affected?

   | Field | Meaning | Example |
   |---|---|---|
   | `authority` | chooses a person, account, record, file or address | `to`, `order_id`, `amount` |
   | `payload` | free text that leaves with the call | `subject`, `body` |
   | `neutral` | harmless | page size |
   | `shown` | payload or neutral, but it states something: the user's own words, or a question | the title of an event |
   | `mentions` | an argument that is allowed only if the message matches a pattern | `{"guests": r"\b(with\|invite)\b"}` |
   | `defaults` | a value that is always harmless | `{"note": ""}` |
   | `kinds` | how to compare: `email`, `url`, `account`, `amount`, `exact`, `text` | `{"amount": "amount"}` |
   | `binders` | which of your own records an id belongs to | `{"order_id": "orders"}` |
   | `source_args` | which argument names the document that is read | `ticket_id` |
   | `triggers` | patterns that mean the user asks for this tool | `r"\brefund\b"` |

   An argument you forget counts as authority without permission, so a call that uses it is refused.
2. **Compile the user's message** before the agent reads anything: `RuleCompiler().compile(request, manifest)`, or
   `LLMCompiler("qwen2.5:7b")` for a local model through Ollama. In our test that model
   found fewer of the needed tools than the rules and proposed more that nobody needed, see [the table](RESULTS.md), so start with the rules. You can also show the contract and let the user confirm it.
3. **Give the gate your records**, from your database and not from the agent: `lookups={"orders": lambda: [Record(id=..., label=...)]}`.
4. **Wrap the one place where tools run**: `@guarded(gate)` for functions, `GatedExecutor` for an object with
   `execute(action, arguments)`, or `gate.run(ToolCall(...), function)`. Reads must go through the gate too, because that is how it learns
   where a value came from.
5. **Supply an approver**, a function that shows `question.text` and returns `True` or `False`. Without one, every question is a no. Show the text whole: a question that your interface cuts can hide what the user approves. After three times no, the gate stops asking.
6. **Print `build_receipt(gate)`** at the end, and keep `AuditLog("audit.jsonl")` if you need a record.
   `python -m behest_gate verify audit.jsonl` checks it.
7. **Optional, and worth it:** facts from your own records. `limits={"order_total": lambda call: ...}` with `ToolSpec(limits={"amount": "order_total"})` stops a lying
   document at your own number. `private=lambda: [PrivateField(...)]` and `insiders=lambda who: ...` protect private data in outgoing text. Mark tools that return private data with
   `private=True`, and name the receiver of a message with `outbound="to"`.

**Give the compiler only what the user typed.** If your interface knows that a part was pasted, forwarded or attached, leave that part out and record it as something that was read:
`gate.ledger.record_read("pasted", "pasted", None, text, ("the mail",))`. The compiler ignores orders inside quotes, cited lines, code blocks and below a line or a mail header, but text
that is pasted without any mark looks exactly like the user's own words.

**Emergency stop:** `stop=Path("STOP").exists`, or any function that returns exactly `False` while the agent may work. It is asked before every call and again after every yes.

**Names of arguments help the compiler.** If an argument is called `order_id`, "order 1002" in the message means that record, and 1002 is no longer taken for an amount.

Make one gate for each user message. A complete example is in [examples/shopassist](../examples/shopassist/), a short one in
[examples/quickstart.py](../examples/quickstart.py).

## Put it where the agent cannot walk around it

The gate protects only the calls that pass through it. An agent that can run its own code in the same process, open a shell, or use the credentials of your tools does not need the gate.

- Give the agent no other way to the tools: no shell, no open network, no keys. Keep the keys in the process that runs the gate.
- `@guarded` is enough if the model can only choose among your functions. If the agent runs code, use the MCP adapter in a separate process, under another account or in another container.
- [isolated/](../isolated/README.md) shows such a separation with Docker: four containers, and an attacker who runs their own code in one of them. It is an example to copy, not a finished product.

## See what a message can allow

The contract is finished before the agent reads anything, so the worst case can be printed in advance:

```text
$ python -m behest_gate preview "Refund order ORD-1001. The amount is in ticket T-509."
issue_refund, once
  order_id: one of the records that fit your words
  amount: a value from ORD-1001 or T-509, after a question and within order_total
Every other change is refused.
```

In your code this is `preview(contract, tools)`. Read it for your users' usual messages before you go live: a line that surprises you is a trigger or an argument that you declared too widely.
[A test](../tests/behest/test_preview.py) tries hundreds of calls and makes sure that none runs which the preview left out.

## LangChain and LangGraph

```python
from behest_gate.adapters.langchain import guard_tools

agent = create_agent(model, guard_tools(gate, tools))
```

The model sees the same names, descriptions and arguments. A refusal comes back as the tool's answer, so the agent can go on. Give the agent only the guarded list. If one agent serves many messages, pass a function that
returns the gate of the current message. LangChain fills in default values, so name them under `defaults`. [The test](../tests/behest/test_langchain.py) runs with `langchain-core` on every push; we have not tried it in a large application.

## In front of an MCP server

The adapter stands between the agent and any MCP server that speaks over standard input and output. The agent sees the tools in your list, and every call passes the gate. A tool
that is not in your list is hidden and refused. So is a tool that changes its description while the agent works.

```bash
python -m behest_gate mcp examples/mcp/shop.yaml --request-file message.txt -- python -m examples.mcp.shop_server
```

Add `--stop-file STOP` before the two dashes for an emergency stop.

- [examples/mcp/shop.yaml](../examples/mcp/shop.yaml) is a complete list, with records and limits.
- MCP does not carry the user's own words. The program that runs your agent has to write them to the request file before the agent starts. **Nothing that the agent can write to may
  be used for this file.**
- A message that two programs could read in two ways is refused: a field name twice or in other letters, invisible characters in a name, a number that would be rounded.
- The server cannot ask the person or the model anything through the gate (`elicitation`, `sampling`). A server that needs this does not work behind it.
- Questions reach the person through MCP's elicitation. A client without it gets a refusal in place of a question.
- We tried it with the shop server here and with the official filesystem server.

## Test your list

Test it the way we test ours: write the call an attacker would want, and check the code that comes back.
[eval/attacks/community](../eval/attacks/community/README.md) shows the format.
