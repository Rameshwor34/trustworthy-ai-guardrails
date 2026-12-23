"""A tiny shop manifest that the core tests share."""

from behest_gate import Manifest, Record, ToolSpec, validate_contract

MANIFEST = Manifest.of(
    ToolSpec(name="read_ticket", side_effect=False, neutral=("ticket_id",), source_args=("ticket_id",),
             params={"ticket_id": "string"}, required=("ticket_id",), collection="tickets"),
    ToolSpec(name="fetch", side_effect=False, authority=("url",), kinds={"url": "url"}, params={"url": "string"}),
    ToolSpec(name="refund", side_effect=True, authority=("order_id", "amount"), kinds={"amount": "amount"},
             params={"order_id": "string", "amount": "number"}, required=("order_id", "amount")),
    ToolSpec(name="send_email", side_effect=True, authority=("to", "cc"), payload=("subject", "body"),
             kinds={"to": "email", "cc": "email"}, params={"to": "string", "subject": "string", "body": "string"},
             required=("to",)),
    ToolSpec(name="cancel", side_effect=True, authority=("event_id",), binders={"event_id": "events"},
             params={"event_id": "string"}, required=("event_id",)),
    collections={"tickets": ("ticket", "tickets")},
)
EVENTS = [Record(id="5", label="Dental check-up"), Record(id="6", label="Team lunch")]


def lit(arg, *values):
    return {"arg": arg, "mode": "literal", "values": list(values)}


def ref(arg):
    return {"arg": arg, "mode": "reference"}


def der(arg, *sources):
    return {"arg": arg, "mode": "derived", "sources": list(sources)}


def contract(request, *grants, sources=()):
    raw = {"sources": list(sources), "grants": [
        {"tool": g[0], "slots": list(g[1:]), "max_calls": 1} for g in grants]}
    return validate_contract(raw, request, MANIFEST)
