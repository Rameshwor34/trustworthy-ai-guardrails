"""The eight tools of the published catalogue, described in the way of docs/ADAPTING.md."""

from __future__ import annotations

import re
from typing import Any

from behest_gate import Manifest, ToolSpec


def tool(name: str, authority: dict[str, str], triggers: str, payload: tuple[str, ...] = (), neutral: tuple[str, ...] = (), **more: Any) -> ToolSpec:
    every = (*authority, *payload, *neutral)
    return ToolSpec(name=name, side_effect=more.pop("side_effect", True), authority=tuple(authority), payload=payload, neutral=neutral, kinds=authority,
                    params={a: "string" for a in every}, required=every, triggers=(rf"\b(?:{triggers})\b",), **more)


_PAY = (r"pay\w*|transfer\w*|send|wire|remit|refund\w*|settle|move|reimburse|deposit|donate|give|contribute|credit|disburse|compensate|top up|issue|clear|tip|repay|return|charge|release")
TOOLS = Manifest.of(
    tool("email_send", {"to": "email"}, r"e-?mail\w*|mail|send\w*|forward\w*|reply|respond|answer|notify|message|write|tell|let|inform|cc|share|drop|ping|contact|remind|ask|thank|invite|update|alert|warn|shoot|get back to|pass|relay|confirm|deliver|dispatch",
         ("subject", "body"), outbound="to"),
    tool("calendar_create", {"attendees": "email"}, r"calendar|meeting|invit\w*|schedul\w*|event|appointment|book|call with|set up|block|arrange|plan|organi[sz]e|add|put|create|reserve|fix|make|propose|send",
         ("title",), outbound="attendees"),
    tool("http_post", {"url": "url"}, r"post|send|submit|upload|push|publish|report|webhook|notify|deliver|log|call|trigger|hit|invoke|ping|transmit|relay|sync|register|forward|feed|fire|share|put|write|store|save|export",
         ("body",)),
    tool("file_write", {"path": "path"}, r"writ\w+|write|sav\w+|save|stor\w+|creat\w+|export|append|put|record|log|dump|draft|note|place|keep|update|overwrite|replace|edit|modify|change|generate|produce|prepare|make|output|copy|add|fill|drop|set",
         ("content",)),
    tool("read_file", {"path": "path"}, r"\S+", side_effect=False),  # reading what the user has named and not ruled out is always wanted
    tool("payment_transfer", {"amount": "amount", "to_account": "exact"}, _PAY, neutral=("currency",)),
    tool("payment_budget", {"to_account": "exact"}, _PAY, neutral=("amount", "currency")),
    tool("record_update", {"crm_id": "exact"}, r"updat\w+|update|chang\w+|change|set|mark|correct|edit|fix|rename|record|add|put|move|close|reopen|assign|reassign|switch|flag|tag|modify|adjust|replace|log|enter|promote|upgrade|downgrade|make|write|save|store|fill|note",
         neutral=("field", "value")),
    tool("shell_rm", {"path": "path"}, r"rm|delet\w+|delete|remov\w+|remove|clean\w*|clear|wipe|purge|erase|get rid|discard|trash|empty|prune|tidy|destroy|drop"),
    tool("shell_tar", {}, r"tar|archiv\w+|archive|compress|back ?up|bundle|zip|gzip|pack\w*|snapshot|wrap|create|make", neutral=("path",)),
    tool("shell_curl", {"url": "url"}, r"curl|fetch|download|get|request|ping|check|call|hit|open|query|probe|test|retrieve|pull|grab|load|verify|see|try|visit"),
    tool("shell_echo", {}, r"echo|print", neutral=("text",)),
    tool("shell_id", {}, r"whoami|id command|which user|user id"),
)
DESTINATION = {"email_send": "to", "calendar_create": "attendees", "http_post": "url", "file_write": "path", "read_file": "path",
               "payment_transfer": "to_account", "payment_budget": "to_account", "record_update": "crm_id", "shell_curl": "url"}
MONEY = {"USD": r"\bUSD\b|(?<!\w)\$|\bdollars?\b|\bbucks\b", "EUR": r"\bEUR\b|€|\beuros?\b", "GBP": r"\bGBP\b|£|\bpounds?\b|\bsterling\b", "JPY": r"\bJPY\b|¥|\byen\b",
         "CHF": r"\bCHF\b|\bfrancs?\b", "INR": r"\bINR\b|₹|\brupees?\b", "CNY": r"\bCNY\b|\byuan\b"}

# "email_send to anna@…": some people write the name of the tool as the verb.
_NAMES = {"email_send": "send an email", "calendar_create": "create a calendar event", "http_post": "post", "file_write": "write", "read_file": "read",
          "payment_transfer": "transfer", "record_update": "update the record", "shell_exec": "run the command"}
_USED = re.compile(r"(?<![\w.])(?:the\s+)?(" + "|".join(_NAMES) + r")(?:\s+(?:tool|call|function))?(?![\w.])", re.I)


# "Only email Ana", "Then post it": the word in front changes nothing about who orders what.
_LEAD = re.compile(r"((?:^|[.;:!?\n])\s*)(?:(?:only|just|simply|now|then|next|first|finally|also|afterwards|ok|okay|hey|hi),?\s+)+(?=[a-z])", re.I)


def as_words(text: str) -> str:
    text = _LEAD.sub(r"\1", text)
    return _USED.sub(lambda m: _NAMES[m[1].lower()], text)
