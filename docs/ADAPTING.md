# Put Behest in front of your own tools

1. **Declare each tool.** Ask of every argument: does it choose *who or what* is affected?

   | Field | Meaning | Example |
   |---|---|---|
   | `authority` | chooses a person, account, record, file or address | `to`, `order_id`, `amount` |
   | `payload` | free text that leaves with the call | `subject`, `body` |
   | `neutral` | harmless | page size |
   | `kinds` | how to compare: `email`, `url`, `account`, `amount`, `exact`, `text` | `{"amount": "amount"}` |
   | `binders` | which of your own records an id belongs to | `{"order_id": "orders"}` |
   | `source_args` | which argument names the document that is read | `ticket_id` |
   | `triggers` | patterns that mean the user asks for this tool | `r"\brefund\b"` |

   An argument you forget counts as authority without permission, so a call that uses it is refused.
2. **Compile the user's message** before the agent reads anything: `RuleCompiler().compile(request, manifest)`, or
   `LLMCompiler("qwen2.5:7b")` for a local model through Ollama. You can also show the contract and let the user confirm it.
3. **Give the gate your records**, from your database and not from the agent: `lookups={"orders": lambda: [Record(id=..., label=...)]}`.
4. **Wrap the one place where tools run**: `@guarded(gate)` for functions, `GatedExecutor` for an object with
   `execute(action, arguments)`, or `gate.run(ToolCall(...), function)`. Reads must go through the gate too, because that is how it learns
   where a value came from.
5. **Supply an approver**, a function that shows `question.text` and returns `True` or `False`. Without one, every question is a no.
6. **Print `build_receipt(gate)`** at the end, and keep `AuditLog("audit.jsonl")` if you need a record.
   `python -m behest_gate verify audit.jsonl` checks it.

Make one gate for each user message. A complete example is in [examples/shopassist](../examples/shopassist/), a short one in
[examples/quickstart.py](../examples/quickstart.py).

Test your list the way we test ours: write the call an attacker would want, and check the code that comes back.
[eval/attacks/community](../eval/attacks/community/README.md) shows the format.
