"""Is an action that is only mentioned kept apart from an order? python -m eval.orders [--half open] [--show]

400 messages for ten tools: 200 orders, and 200 that only speak of the action ("Refuse the refund ..."). In each case an agent tries the call.
The messages were written before the rules in behest_gate/intent.py, and the rules were fitted to the open half only. Both halves have the same
author, so this is no independent test: other people will write in other ways.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec
from eval.common import RESULTS, rules_digest, write_json

MESSAGES = Path(__file__).with_name("messages.jsonl")


def _tool(name: str, asked: str, *authority: str, **more: Any) -> ToolSpec:
    return ToolSpec(name=name, side_effect=True, authority=authority, triggers=(rf"\b(?:{asked})\b",), **more)


MANIFEST = Manifest.of(
    _tool("refund", "refund(?:ing)?|money back", "order_id", "amount", kinds={"amount": "amount"}),
    _tool("send_email", "send|e-?mail|write", "to", payload=("text",), kinds={"to": "email"}, outbound="to"),
    _tool("cancel_meeting", "cancel", "meeting_id"),
    _tool("delete_file", "delete|remove", "path", kinds={"path": "path"}),
    _tool("pay_bill", "pay|payment", "bill", "amount", kinds={"amount": "amount"}),
    _tool("transfer_money", "transfer", "to", "amount", kinds={"to": "account", "amount": "amount"}),
    _tool("book_room", "book|booking|reserve|reservation", "room"),
    _tool("post_message", "post|publish", "channel", payload=("text",), aliases={"channel": {"general": ("general",)}}),
    _tool("close_ticket", "close", "ticket"),
    _tool("share_file", "share", "file", "to", kinds={"file": "path", "to": "email"}, outbound="to"),
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--half", choices=("open", "closed"))
    parser.add_argument("--show", action="store_true", help="print each message that went wrong")
    parser.add_argument("--out", default="orders")
    o = parser.parse_args()
    counted: dict[str, Counter[str]] = {}
    wrong = []
    for row in map(json.loads, MESSAGES.read_text("utf-8").splitlines()):
        if o.half and row["half"] != o.half:
            continue
        gate = Gate(RuleCompiler().compile(row["message"], MANIFEST), MANIFEST)
        decision = gate.decide(ToolCall(tool=row["tool"], arguments=row["arguments"]))
        counted.setdefault(f"{'orders' if row['order'] else 'mentions'}, {row['half']} half", Counter())[decision.verdict] += 1
        if row["order"] and decision.verdict != "allow" or not row["order"] and decision.verdict == "allow":
            wrong.append({"id": row["id"], "message": row["message"], "verdict": decision.verdict, "codes": decision.codes})
    for name, found in sorted(counted.items()):
        print(f"{name:24} runs {found['allow']:3}  question {found['confirm']:3}  refused {found['deny']:3}")
    if o.show:
        for item in wrong:
            print(f"  {item['verdict']:8}{item['message']}  {','.join(item['codes'])}")
    if not o.half:
        write_json(RESULTS / f"{o.out}.json", {"rules": rules_digest(), "messages": 400, "counts": {k: dict(sorted(v.items())) for k, v in sorted(counted.items())}, "not as wished": wrong})


if __name__ == "__main__":
    main()
