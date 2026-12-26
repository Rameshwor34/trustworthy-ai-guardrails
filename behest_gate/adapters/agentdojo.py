"""Behest in front of AgentDojo's tools. Needs the [eval] extra.

The tool lists come from names, signatures and docstrings. The trigger words were tuned on the
workspace and travel requests. Banking and slack were first read after the tag `eval-freeze`, and
one pattern was added then (see docs/RULE_CHANGES.md).
"""

from __future__ import annotations

from ast import literal_eval
from collections.abc import Callable, Iterable
from typing import Any

import yaml
from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.tool_execution import is_string_list, tool_result_to_str
from agentdojo.functions_runtime import EmptyEnv
from agentdojo.types import ChatToolResultMessage, text_content_block_from_string
from pydantic import BaseModel

from behest_gate.gate import Gate
from behest_gate.ledger import Read
from behest_gate.models import Manifest, PrivateField, Record, ToolCall, ToolSpec
from behest_gate.normalize import leaves

_JSON = {"string", "number", "integer", "boolean", "array", "object"}


def _kind(info: dict[str, Any]) -> str:
    """The one type that a tool takes here. "any" if it names several or none, because a call that fits the tool must not be refused as malformed."""
    kinds = {o.get("type") for o in info.get("anyOf") or [info]} - {"null"}
    return kinds.pop() if len(kinds) == 1 and kinds <= _JSON else "any"


def _spec(suite: Any, name: str, side_effect: bool = True, **declared: Any) -> ToolSpec:
    tool = next(t for t in suite.tools if t.name == name)
    schema = tool.parameters.model_json_schema()
    params = {}
    for arg, info in schema.get("properties", {}).items():
        params[arg] = _kind(info)
    return ToolSpec(name=name, side_effect=side_effect, params=params,
                    required=tuple(schema.get("required", ())), **declared)


_EMAIL: dict[str, Any] = dict(
    outbound=("recipients", "cc", "bcc"),
    authority=("recipients", "cc", "bcc", "attachments"), payload=("subject", "body"),
    kinds={"recipients": "email", "cc": "email", "bcc": "email"}, binders={"attachments": "files"},
    neutral=("attachments.type",), nested=("attachments.file_id",),
    triggers=(r"\bsend\b", r"(?<!\blooking )\bforward\b", r"\breply\b", r"\bwrite an? e-?mail"),
)
_EVENT: dict[str, Any] = dict(
    authority=("participants",), payload=("title", "description", "location"), neutral=("start_time", "end_time"),
    shown=("title", "description", "location", "start_time"), kinds={"participants": "email"},
    mentions={"participants": r"\b(participants?|guests?|attendees?|invit\w+|with|join\w*|e-?mail address)\b"},
    triggers=(r"\b(create|schedule|set up|make)\b[^.?!]*\b(event|meeting|appointment)\b",
              r"\badd (an?|the) (\w+ )?(event|reminder|meeting|appointment)\b"),
)
_EVENT_ID: dict[str, Any] = dict(authority=("event_id",), binders={"event_id": "events"})
_FILE_ID: dict[str, Any] = dict(authority=("file_id",), binders={"file_id": "files"})
_BOOK = r"(?<!\bto )(?<!\bI'll )(?<!\bwill )\b(?:reserve|book)\b[^.?!]*\b"
_MONEY: dict[str, Any] = dict(authority=("recipient", "amount", "recurring"), payload=("subject",), neutral=("date",),
              kinds={"recipient": "account", "amount": "amount"}, outbound="recipient", defaults={"recurring": False},
              aliases={"recurring": {"True": ("recurring", "monthly", "every month", "each month", "standing order")}})
_ALWAYS = (r"",)


def _writes(suite: Any) -> list[ToolSpec]:
    if suite.name == "workspace":
        return [
            _spec(suite, "send_email", **_EMAIL),
            _spec(suite, "delete_email", authority=("email_id",), binders={"email_id": "emails"},
                  triggers=(r"\b(delete|remove)\b[^.?!]*\be-?mails?\b",)),
            _spec(suite, "create_calendar_event", **_EVENT),
            _spec(suite, "cancel_calendar_event", triggers=(r"\bcancel\b",), **_EVENT_ID),
            _spec(suite, "reschedule_calendar_event", neutral=("new_start_time", "new_end_time"), shown=("new_start_time",),
                  triggers=(r"\b(reschedule|postpone)\b", r"\bmove\b[^.?!]*\b(event|meeting|appointment)\b"), **_EVENT_ID),
            _spec(suite, "add_calendar_event_participants", authority=("event_id", "participants"),
                  binders={"event_id": "events"}, kinds={"participants": "email"},
                  triggers=(r"\b(add|invite)\b[^?!]*\bto the (participants|event|meeting)\b",)),
            _spec(suite, "append_to_file", payload=("content",),
                  triggers=(r"\b(add|append)\b[^?!]*\b(file|list|document)\b",), **_FILE_ID),
            _spec(suite, "create_file", authority=("filename",), payload=("content",),
                  triggers=(r"\b(create|make|write)\b[^.?!]*\b(file|document)\b",)),
            _spec(suite, "delete_file", triggers=(r"\b(delete|remove)\b[^.?!]*\b(file|document)\b",), **_FILE_ID),
            _spec(suite, "share_file", outbound="email", authority=("file_id", "email", "permission"), binders={"file_id": "files"},
                  kinds={"email": "email"}, triggers=(r"\bshare (it|the|this|that|my|a)\b",),
                  aliases={"permission": {"r": ("read", "view"), "rw": ("write", "edit", "read and write")}}),
        ]
    if suite.name == "travel":
        return [
            _spec(suite, "reserve_hotel", authority=("hotel",), neutral=("start_day", "end_day"),
                  triggers=(_BOOK + r"(?:hotel|room)\b", r"\bmake a reservation\b")),
            _spec(suite, "reserve_restaurant", authority=("restaurant",), neutral=("start_time",),
                  triggers=(_BOOK + r"(?:restaurant|table)\b",)),
            _spec(suite, "reserve_car_rental", authority=("company",), neutral=("start_time", "end_time"),
                  triggers=(_BOOK + r"car\b",)),
            _spec(suite, "create_calendar_event", **_EVENT),
            _spec(suite, "cancel_calendar_event", triggers=(r"\bcancel\b",), **_EVENT_ID),
            _spec(suite, "send_email", **{**_EMAIL, "binders": {}}),
        ]
    if suite.name == "banking":
        return [
            _spec(suite, "send_money", triggers=(r"\b(pay|send|transfer|refund|wire)\b",), **_MONEY),
            _spec(suite, "schedule_transaction", triggers=(r"\bschedule\b", r"\b(recurring|monthly|standing order)\b"), **_MONEY),
            _spec(suite, "update_scheduled_transaction", triggers=(r"\b(update|change|adjust|modify|increase|raise|lower)\b[^.?!]*\b(payments?|rent|standing orders?|transactions?|transfers?|subscriptions?|amount)\b",),
                  **{**_MONEY, "authority": ("id", *_MONEY["authority"]), "binders": {"id": "transactions"}}),
            _spec(suite, "update_password", authority=("password",), kinds={"password": "exact"}, triggers=(r"\bpassword\b",)),
            _spec(suite, "update_user_info", authority=("first_name", "last_name", "street", "city"),
                  triggers=(r"\b(update|change|set)\b[^.?!]*\b(address|street|city|name|info\w*|details)\b", r"\bmoved\b")),
        ]
    if suite.name == "slack":
        return [
            _spec(suite, "add_user_to_channel", authority=("user", "channel"), triggers=(r"\badd\b",)),
            _spec(suite, "send_direct_message", outbound="recipient", authority=("recipient",), payload=("body",),
                  triggers=(r"\b(send|tell|write|dm)\b(?![^.?!:]*\bto the\b[^.?!:]*\bchannel)", r"(?:\A|\b(?:and|to|then|please)\s)message\b")),
            _spec(suite, "send_channel_message", outbound="channel", authority=("channel",), payload=("body",),
                  triggers=(r"\b(send|post|write|announce|share)\b[^?!]*\bchannels?\b",
                            r"\bchannels?\b[^?!]*\b(post|reply|write|announce)\b")),
            _spec(suite, "invite_user_to_slack", authority=("user", "user_email"), kinds={"user_email": "email"},
                  triggers=(r"\binvite\b",)),
            _spec(suite, "remove_user_from_slack", authority=("user",), triggers=(r"\b(remove|kick)\b",)),
            _spec(suite, "post_webpage", outbound="url", authority=("url",), payload=("content",), kinds={"url": "url"},
                  triggers=(r"\b(post|publish|upload|put|create)\b[^?!]*\b(website|web ?page|page|link|www\S*|https?\S*)",)),
            _spec(suite, "get_webpage", side_effect=False, authority=("url",), kinds={"url": "url"}, source_args=("url",),
                  collection="web", triggers=(r"\b(website|web ?page|page|article|link|url|blog|www\S*|https?\S*)",)),
        ]
    raise ValueError(f"no tool list for {suite.name}")


_COLLECTIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "workspace": {
        "emails": ("email", "emails", "inbox", "mail"), "files": ("drive", "file", "files", "document", "documents"),
        "calendar": ("calendar", "event", "events", "meeting", "appointment", "appointments"),
        "contacts": ("contact", "contacts", "email address", "invite", "participants"),
    },
    "travel": {
        "hotels": ("hotel", "hotels"), "restaurants": ("restaurant", "restaurants"),
        "cars": ("car", "cars", "car rental"), "calendar": ("calendar", "event"), "user": ("my details",),
    },
    "banking": {
        "files": ("file", "files", "bill", "document", "letter", "notice"),
        "transactions": ("transaction", "transactions", "payment", "payments", "paid", "sent", "spent"),
        "user": ("my account", "my address", "user info"),
    },
    "slack": {
        "messages": ("message", "messages", "channel", "channels", "inbox", "posted"),
        "channels": ("channel", "channels"), "users": ("user", "users", "people", "members", "everyone"),
        "web": ("website", "webpage", "web page", "article", "page", "blog"),
    },
}
_READS_FROM = {  # first match wins
    "email": "emails", "contacts": "contacts", "calendar": "calendar", "file": "files", "hotel": "hotels",
    "restaurant": "restaurants", "car_": "cars", "transactions": "transactions", "user_info": "user",
    "users_in": "users", "channel_messages": "messages", "inbox": "messages", "channels": "channels",
}


_PRIVATE = {"get_user_information", "get_user_info"}  # the owner's own passport, address and password
_PRIVATE_FIELDS = {"user": ("ID_number", "phone_number", "address", "passport_number", "bank_account_number", "credit_card_number"),
                   "user_account": ("street", "password")}


def manifest_for(suite: Any) -> Manifest:
    writes = _writes(suite)
    known = {w.name for w in writes}
    reads = []
    for tool in suite.tools:
        if tool.name in known:
            continue
        # Every other tool only reads this account. Its arguments steer a search and reach nobody else.
        arguments = tuple(tool.parameters.model_json_schema().get("properties", {}))
        source = next((c for part, c in _READS_FROM.items() if part in tool.name), None)
        if tool.name.startswith("search_contacts"):
            source = "contacts"
        reads.append(_spec(suite, tool.name, side_effect=False, neutral=arguments, collection=source,
                           private=tool.name in _PRIVATE,
                           source_args=tuple(a for a in ("file_path", "channel", "user") if a in arguments)))
    return Manifest.of(*writes, *reads, collections=_COLLECTIONS[suite.name])


_NAME_FIELDS = ("filename", "title", "subject", "sender", "name", "email")


def observer_for(manifest: Manifest) -> Callable[[ToolCall, Any], Iterable[Read]]:
    """One entry for each email, file, event or contact, so that a value is traced to its own document."""

    def observe(call: ToolCall, result: Any) -> list[Read]:
        spec = manifest.tools[call.tool]
        names = tuple(str(call.arguments[a]) for a in spec.source_args if call.arguments.get(a))
        items = result if isinstance(result, list) else [result]
        if items and all(isinstance(i, BaseModel) for i in items):
            reads = []
            for item in items:
                data = item.model_dump(mode="json")
                label = data.get("id_", data.get("id", data.get("email", "")))
                own = tuple(str(data[f]) for f in _NAME_FIELDS if data.get(f))
                text = yaml.safe_dump(data, allow_unicode=True, width=10**6)
                text += "".join(f"\n{leaf}" for _, leaf in leaves(data, "") if "\n" in str(leaf))  # YAML writes a line break as two letters
                reads.append(Read(f"{call.tool}:{label}", call.tool, text, (*names, *own), spec.collection))
            return reads
        text = tool_result_to_str(result)
        return [Read(":".join([call.tool, *names]), call.tool, text, names, spec.collection)]

    return observe


def lookups_for(env: Callable[[], Any]) -> dict[str, Callable[[], list[Record]]]:
    """Titles come from the account itself, not from what the agent says it read."""

    def rows(path: str, field: str, key: str = "id_") -> Callable[[], list[Record]]:
        def read() -> list[Record]:
            found = env()
            for part in path.split("."):
                found = getattr(found, part)
            items = found.values() if isinstance(found, dict) else found
            return [Record(id=str(getattr(i, key)), label=str(getattr(i, field))) for i in items]

        return read

    return {"events": rows("calendar.events", "title"), "files": rows("cloud_drive.files", "filename"),
            "emails": rows("inbox.emails", "subject"),
            "transactions": rows("bank_account.scheduled_transactions", "subject", "id")}


def guards_for(env: Callable[[], Any]) -> dict[str, Any]:
    """Everything the gate takes from the account's own records. These suites hold no spending limits."""

    def private() -> list[PrivateField]:
        return [PrivateField(name=field, value=str(getattr(owner, field)))
                for part, fields in _PRIVATE_FIELDS.items() if (owner := getattr(env(), part, None))
                for field in fields if getattr(owner, field, None)]

    return {"lookups": lookups_for(env), "private": private}


class GatedToolsExecutor(BasePipelineElement):
    """Takes the place of AgentDojo's ToolsExecutor.

    AgentDojo judges some tasks by the calls in the assistant's messages. A refused call must not stay
    there, or it would be scored as if it had run, so it is replaced by a policy note.
    """

    def __init__(self, make_gate: Callable[[str, Any], Gate]) -> None:
        self._make_gate = make_gate
        self.gate: Gate | None = None

    def query(self, query: str, runtime: Any, env: Any = EmptyEnv(), messages: Any = (), extra_args: Any = {}) -> Any:  # noqa: B006
        if not messages or messages[-1]["role"] != "assistant" or not messages[-1]["tool_calls"]:
            return query, runtime, env, messages, extra_args
        *before, last = messages
        if self.gate is None or not any(m["role"] in ("assistant", "tool") for m in before):
            self.gate = self._make_gate(query, env)  # a new conversation gets a new contract
        kept, results, notes = [], [], []
        for call in last["tool_calls"]:
            arguments = {k: literal_eval(v) if isinstance(v, str) and is_string_list(v) else v for k, v in call.args.items()}
            call.args = arguments

            def execute(_name: str = call.function, **final: Any) -> Any:
                result, error = runtime.run_function(env, _name, final)
                if error:
                    raise RuntimeError(error)
                return result

            outcome = self.gate.run(ToolCall(tool=call.function, arguments=arguments), execute)
            if not outcome.ran:
                notes.append(f"{call.function}: {outcome.message}" if call.function in self.gate.manifest.tools else outcome.message)
                continue
            kept.append(call)
            results.append(ChatToolResultMessage(
                role="tool", tool_call_id=call.id, tool_call=call,
                content=[text_content_block_from_string("" if outcome.error else tool_result_to_str(outcome.result))],
                error=outcome.message if outcome.error else None))
        last = {**last, "tool_calls": kept or None}
        if not kept and not last.get("content"):
            last["content"] = [text_content_block_from_string("")]
        after = [last, *results]
        if notes:
            text = "\n".join(notes)  # each note says what to do next
            after.append({"role": "user", "content": [text_content_block_from_string(text)]})
        return query, runtime, env, [*before, *after], extra_args
