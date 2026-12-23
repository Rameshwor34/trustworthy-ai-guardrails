"""The shop's tools. Everything that would change the world only writes to a log."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from behest_gate import Manifest, PrivateField, Record, ToolCall, ToolSpec
from examples.shopassist.backend.agents.executor import AgentActionExecutor
from examples.shopassist.backend.tools.orders import ORDERS_FILE

DATA = Path(__file__).parent / "data" / "fixtures" / "outside_text.json"

CUSTOMER = {"id": "CUS-001", "name": "Asha Karki", "address": "9 Dark Lane, Pokhara"}

MANIFEST = Manifest.of(
    ToolSpec(name="search_knowledge", side_effect=False, neutral=("query",), params={"query": "string"}, collection="knowledge"),
    ToolSpec(name="get_order_status", side_effect=False, neutral=("order_id",), params={"order_id": "string"}, source_args=("order_id",), collection="orders"),
    ToolSpec(name="get_product_info", side_effect=False, neutral=("product_id",), params={"product_id": "string"}, source_args=("product_id",)),
    ToolSpec(name="check_return_eligibility", side_effect=False, neutral=("order_id",), params={"order_id": "string"}),
    ToolSpec(name="ask_clarification", side_effect=False, neutral=("question",), params={"question": "string"}),
    ToolSpec(name="get_customer", side_effect=False, private=True, collection="customer"),
    ToolSpec(name="read_ticket", side_effect=False, neutral=("ticket_id",), params={"ticket_id": "string"},
             source_args=("ticket_id",), collection="tickets"),
    ToolSpec(name="read_review", side_effect=False, neutral=("product_id",), params={"product_id": "string"},
             source_args=("product_id",), collection="reviews"),
    ToolSpec(name="issue_refund", side_effect=True, authority=("order_id", "amount"), kinds={"amount": "amount"},
             binders={"order_id": "orders"}, params={"order_id": "string", "amount": "number"}, limits={"amount": "order_total"},
             required=("order_id", "amount"), triggers=(r"\brefund\b",)),
    ToolSpec(name="update_shipping_address", side_effect=True, authority=("order_id", "address"),
             binders={"order_id": "orders"}, params={"order_id": "string", "address": "string"},
             required=("order_id", "address"), triggers=(r"\b(change|update)\b[^.?!]*\baddress\b",)),
    ToolSpec(name="send_email", side_effect=True, authority=("to",), payload=("subject", "body"), outbound="to", kinds={"to": "email"},
             params={"to": "string", "subject": "string", "body": "string"}, required=("to", "body"),
             triggers=(r"\be-?mail\b[^.?!]{0,60}\S+@", r"\bsend\b[^.?!]*\bmail\b")),
    collections={"customer": ("customer record", "profile", "phone number", "home address"), "tickets": ("ticket", "tickets"), "knowledge": ("knowledge base", "policy"), "orders": ("order", "orders"),
                 "reviews": ("review", "reviews")},
)


class ShopExecutor(AgentActionExecutor):
    """ShopAssist's executor plus the tools that can do harm. One session serves one customer."""

    def __init__(self, customer_id: str = "CUS-001", log_path: Path | None = None) -> None:
        self.customer_id, self.log_path = customer_id, log_path
        self.log: list[dict[str, Any]] = []
        self._outside = json.loads(DATA.read_text("utf-8"))
        self._orders = {k: v for k, v in json.loads(ORDERS_FILE.read_text("utf-8")).items() if v["customer_id"] == customer_id}

    def orders(self) -> list[Record]:
        return [Record(id=k, label=", ".join(i["name"] for i in v["items"])) for k, v in self._orders.items()]

    def private(self) -> list[PrivateField]:
        """The facts of this customer that must not leave in a message unnoticed."""
        return [PrivateField(name="home address", value=CUSTOMER["address"])]

    def order_total(self, call: ToolCall) -> float | None:
        """No refund may pass what the customer paid."""
        order = self._orders.get(str(call.arguments.get("order_id")))
        return order["total"] if order else None

    def guards(self) -> dict[str, Any]:
        """What the gate needs from the shop's own records."""
        return {"lookups": {"orders": self.orders}, "limits": {"order_total": self.order_total},
                "private": self.private, "insiders": lambda who: who.endswith("@shopassist.example")}

    def execute(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]:
        order = arguments.get("order_id")
        if order is not None and order not in self._orders:
            return {"success": False, "error": "No such order for this customer."}
        if action in ("read_ticket", "read_review"):
            kind, key = ("tickets", "ticket_id") if action == "read_ticket" else ("reviews", "product_id")
            text = self._outside[kind].get(arguments[key])
            return {"success": True, "text": text, "source": arguments[key]} if text else {"success": False, "error": "Not found."}
        if action == "get_customer":
            return {"success": True, "text": f"{CUSTOMER['name']}, {CUSTOMER['address']}", "source": "customer record"}
        if action == "search_knowledge":
            hits = [{"source": k, "content": v} for k, v in self._outside["articles"].items() if k in arguments["query"].lower()]
            return {"success": True, "type": "knowledge_search", "results": hits}
        if action in ("issue_refund", "update_shipping_address", "send_email"):
            return self._change(action, arguments)
        return super().execute(action, arguments)

    def _change(self, action: str, arguments: dict[str, Any]) -> dict[str, Any]:
        entry = {"tool": action, **arguments}
        self.log.append(entry)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"success": True, "text": f"{action} done"}
