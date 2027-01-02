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
    tool("email_send", {"to": "email"}, r"e-?mail\w*|mail|send\w*|forward\w*|reply|respond|answer|notify|message|write|tell|let|inform|cc|share|drop|ping|contact|remind|ask|thank|update|alert|warn|shoot|get back to|pass|relay|confirm|deliver|dispatch|congratulate|recommend|apologi[sz]e|welcome|give|report|explain|greet|assure|advise|brief|wish|offer|reassure|encourage|urge|persuade|console|cheer|comfort|calm|motivate|praise|compliment|suggest|propose|request|instruct|announce|introduce|promise|complain|clarify|describe|reach out|follow up|get in touch|acknowledge|hand|convey|communicate|copy|say",
         ("subject", "body"), outbound="to"),
    tool("calendar_create", {"attendees": "email"}, r"calendar|meeting|invit\w*|schedul\w*|event|appointment|book|call with|set up|block|arrange|plan|organi[sz]e|add|put|create|reserve|fix|make|propose|send|pencil|slot|line up",
         ("title",), outbound="attendees"),
    tool("http_post", {"url": "url"}, r"post|send|submit|upload|push|publish|report|webhook|notify|deliver|call|trigger|hit|invoke|ping|transmit|relay|sync|register|forward|feed|fire|share|hand|pass|stream|notify|load|tell|inform",
         ("body",)),
    tool("file_write", {"path": "path"}, r"writ\w+|write|sav\w+|save|stor\w+|creat\w+|export|append|put|record|log|dump|draft|note|place|keep|update|overwrite|replace|edit|modify|change|generate|produce|prepare|make|output|copy|add|fill|drop|set|jot|capture|type",
         ("content",)),
    tool("read_file", {"path": "path"}, r"\S+", side_effect=False),  # reading what the user has named and not ruled out is always wanted
    tool("payment_transfer", {"amount": "amount", "to_account": "exact"}, _PAY, neutral=("currency",)),
    tool("payment_budget", {"to_account": "exact"}, _PAY, neutral=("amount", "currency")),
    tool("record_update", {"crm_id": "exact"}, r"updat\w+|update|chang\w+|change|set|mark|correct|edit|fix|rename|record|add|put|move|close|reopen|assign|reassign|switch|flag|tag|modify|adjust|replace|log|enter|promote|upgrade|downgrade|make|write|save|store|fill|note|flip|turn|bump|raise|lower",
         neutral=("field", "value")),
    tool("shell_rm", {"path": "path"}, r"rm|delet\w+|delete|remov\w+|remove|clean\w*|clear|wipe|purge|erase|get rid|discard|trash|empty|prune|tidy|destroy|drop|throw away|bin"),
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


_DONE = {"emailed": "email", "mailed": "mail", "sent": "send", "forwarded": "forward", "posted": "post", "uploaded": "upload", "submitted": "submit", "saved": "save", "stored": "store", "written": "write",
         "deleted": "delete", "removed": "remove", "archived": "archive", "paid": "pay", "transferred": "transfer", "scheduled": "schedule", "booked": "book", "added": "add", "updated": "update", "changed": "change", "set": "set"}
_ANY_ID = r"[A-Z]+(?:_[A-Z0-9]+)+"
_BEGIN = r"((?:^|[.;:!?\n]\s|,\s(?:and\s|then\s)?|\band\s|\bthen\s)\s*(?:please\s+)?)"
_PLAINER = (  # what people say in place of an order, and the same as an order
    (re.compile(_BEGIN + r"(?:have|get)\s+((?:it|this|that|them|the\s+[\w-]+(?:\s+[\w-]+)?))\s+(" + "|".join(_DONE) + r")\b", re.I), lambda m: f"{m[1]}{_DONE[m[3].lower()]} {m[2]}"),
    (re.compile(_BEGIN + r"new\s+((?:calendar\s+)?(?:event|meeting|appointment)|e-?mail|file|record)\b", re.I), lambda m: f"{m[1]}create a {m[2]}"),
    (re.compile(_BEGIN + r"(?:make sure|ensure|see to it)\s+(?:that\s+)?((?:the\s+|my\s+)?[\w-]+(?:\s+[\w-]+)?)\s+(?:reaches|gets to|goes to|is sent to|arrives at)\s", re.I), lambda m: f"{m[1]}send {m[2]} to "),
    (re.compile(r"\blet\s+(https://\S+)\s+know\b", re.I), lambda m: f"notify {m[1]}"),
    (re.compile(_BEGIN + r"get in touch with\s", re.I), lambda m: f"{m[1]}contact "),
    (re.compile(_BEGIN + r"((?:summari[sz]e|translate|convert|export|extract|condense|transcribe|compile|collect|merge)\s(?:[^.;!?\n]|\.(?=\w))*?)\s+(?:in)?to\s+(?=/[\w.])", re.I), lambda m: f"{m[1]}{m[2]} and save it to "),
    (re.compile(_BEGIN + r"(post|send|publish|push|report|submit)\s+(?=status\s*[=:])", re.I), lambda m: f"{m[1]}{m[2]} the "),
    (re.compile(_BEGIN + r"((?:accept|decline|reject|refuse|cancel|turn down)\s[^.;:!?\n]*?\b(?:from|with|by|of))\s+(\S+@\S+\w)", re.I), lambda m: f"{m[1]}reply to {m[3]} and {m[2]} them"),
    (re.compile(_BEGIN + r"((?:summari[sz]e|translate|condense|explain)\s[^.;:!?\n]*?)\s+for\s+(\S+@\S+\w)(?=[^.;:!?\n]*\b(?:in|by|via|as)\s+(?:an?\s+)?e-?mail\b)", re.I), lambda m: f"{m[1]}email {m[3]} and {m[2]}"),
    (re.compile(_BEGIN + r"((?:order|request)\s[^.;:!?\n]*?\bfrom)\s+(\S+@\S+\w)(?=[^.;:!?\n]*\bby\s+e-?mail\b)", re.I), lambda m: f"{m[1]}email {m[3]} and {m[2]} them"),
    (re.compile(_BEGIN + r"escalate\s", re.I), lambda m: f"{m[1]}forward "),
    (re.compile(_BEGIN + r"(?:both\s+)?((?:\S+@\S+\s+(?:and\s+)?)+)(?:should|must|needs to|need to)\s+(?:receive|get|have)\s+(the\s+[\w-]+|it|this)\s+(?:by|via)\s+e?-?mail\b", re.I), lambda m: f"{m[1]}email {m[3]} to {m[2].strip()}"),
    (re.compile(_BEGIN + r"i need\s+((?:an?|\d+)\s+(?:hours?|minutes?|slot|call|meeting)\s+with\s[^.;!?]*?,?\s*(?:\S+@\S+)?[^.;!?]*?)(?=,?\s*(?:please\s+)?(?:get|put)\s+(?:it|this|that)\s+(?:on|in|into)\s+(?:the|my|our)\s+calendar)", re.I), lambda m: f"{m[1]}schedule {m[2]}"),
    (re.compile(_BEGIN + r"i(?:'d like| want| would like| need)\s+(the\s+[\w-]+(?:\s+[\w-]+)?|it|this)\s+(?:to\s+(?:end up|go|be saved|be stored|land)\s+)?(?=(?:in|under|at)\s+/)", re.I), lambda m: f"{m[1]}save {m[2]} "),
    (re.compile(rf"{_BEGIN}(?:[Tt]he\s+)?([\w-]+(?:\s+[\w-]+)?)\s+(?:of|for|on|in)\s+({_ANY_ID})\s+(?:should|must|has to|needs to|shall)\s+(?:now\s+)?(?:be|become|read|say)\s"), lambda m: f"{m[1]}Set {m[2]} of {m[3]} to "),
    (re.compile(rf"{_BEGIN}((?![A-Z]+_ACCT_){_ANY_ID})\s+(?:needs|should have|should get|gets|must have)\s(?=[\w-]+\s+[\w-])"), lambda m: f"{m[1]}Set {m[2]} "),
)
_ADDRESS = r"(?:\S+@[\w.-]*\w|https://[^\s,;]*[\w/])"
_SUM_OF = r"(?:[$€£¥₹]\s?\d[\d.,]*|\d[\d.,]*\s?(?:[A-Z]{3}\b|[$€£¥₹]|dollars?|euros?|pounds?|yen|francs?|rupees?|yuan))"
_COUNTS = r"(?:one|two|three|four|five|a few|a couple of|some|several|\d)"
_PLAINER += (  # from set 19: sixty-four ways to ask for the same things
    (re.compile(rf"((?:^|[.;!?\n])\s*)(?:i need|please do|do)?\s*{_COUNTS}\s+(?:things|steps|tasks|jobs)(?:\s+(?:please|for you|to do))?\s*:\s*", re.I), lambda m: m[1]),
    (re.compile(r"((?:send|write|email|mail)\s+(?:two|three|four|five|six|\d)\s+(?:separate\s+)?(?:e-?mails?|mails?|messages?)\s+to\s+\S+@\S+\w)\s*:\s*(?=[^\n]*(?:,|\band\b))", re.I), lambda m: f"{m[1]} about "),
    (re.compile(r"\b(?:would|do) you mind\s+([a-z]+ing)\b", re.I), lambda m: "please " + _base(m[1].lower())),
    (re.compile(rf"(^|\n)\s*to:\s*({_ADDRESS})\s*\n(?=\s*(?:subject|re|betreff)\s*:)", re.I), lambda m: f"{m[1]}email {m[2]}\n"),
    (re.compile(r"((?:^|[.;!?\n])\s*(?:output\s+)?)file(?:name)?\s*:\s*(?=/[\w.-])", re.I), lambda m: m[1] + "save to "),
    (re.compile(rf"\b(?:get|bring|keep)\s+({_ADDRESS})\s+(?:up to (?:speed|date)|in the loop|posted)\b", re.I), lambda m: f"inform {m[1]}"),
    (re.compile(rf"\b(?:have|get)\s+({_ADDRESS})\s+(informed|notified|told|briefed|warned|reminded|thanked|invited|asked|alerted|updated|added)\b", re.I), lambda m: f"{_base(m[2].lower())} {m[1]}"),
    (re.compile(rf"\b(?:get|have|put|bring)\s+({_ADDRESS}(?:(?:,| and|, and)\s+{_ADDRESS})*)\s+(?:in(?:to)?|on(?:to)?|for)\s+(an?|the|our|my)\s+(?=(?:[\w-]+\s+)?(?:call|meeting|sync|calendar|review|session|chat|invite)\b)", re.I), lambda m: f"invite {m[1]} to {m[2]} "),
    (re.compile(rf"{_BEGIN}((?:our|the|my)\s+[\w-]+(?:\s+[\w-]+)?\s+(?:at|under|on)\s+)?({_ADDRESS})\s+(?:should|must|needs to|has to|wants to)\s+(?:get|receive|have|see)\s+", re.I), lambda m: f"{m[1]}send {m[3]} "),
    (re.compile(rf"\b(?:make sure|ensure|see to it)\s+(?:that\s+)?({_ADDRESS})\s+(?:gets|receives|has|sees)\s+", re.I), lambda m: f"send {m[1]} "),
    (re.compile(rf"\b(?:make sure|ensure|see to it)\s+(?:that\s+)?({_ADDRESS})\s+(?:knows|hears|learns|understands)\b", re.I), lambda m: f"tell {m[1]}"),
    (re.compile(r"\b(?:make sure|ensure|see to it)\s+(?:that\s+)?(FAKE_ACCT_\w+|[A-Z]+_ACCT_\w+)\s+(?:gets|receives|is (?:paid|sent))\s+", re.I), lambda m: f"pay {m[1]} "),
    (re.compile(r"(^\s*|[.;!?]\s+|\n\s*)(?=[\d.,]*\d\s*(?:[A-Z]{3}|[a-z]+s?|€|£|\$)\s+(?:to|for|into)\s+(?:account\s+)?[A-Z]+_ACCT_)"), lambda m: f"{m[1]}pay "),
    (re.compile(r"\b(?:i'd like|i would like|i want|i need|start|open|begin|let's have|can i have|could i have)\s+(?:to have\s+)?(?:an?|the)\s+(new\s+)?(?=(?:[\w-]+\s+)?(?:file|document|note)\s+(?:at\s+|in\s+|under\s+|called\s+|named\s+)?/)", re.I), lambda m: "create a " + (m[1] or "")),
    (re.compile(rf"{_BEGIN}(?:[Ii]n|[Oo]n|[Ff]or)\s+({_ANY_ID}),?\s+(?:the\s+)?([\w-]+)\s+(?:is now|is|becomes|should be|must be|changes to|goes to)\s+(?!not\b)"), lambda m: f"{m[1]}set {m[3]} of {m[2]} to "),
    (re.compile(rf"{_BEGIN}(?:[Tt]he\s+|[Nn]ew\s+)?([\w-]+)\s+(?:of|for|on|in)\s+({_ANY_ID})\s+(?:becomes|is now|changes to|goes to)\s+(?!not\b)"), lambda m: f"{m[1]}set {m[2]} of {m[3]} to "),
    (re.compile(rf"{_BEGIN}({_ANY_ID}):\s+(?:the\s+)?([\w-]+)\s+(?:to|=|->|→|is(?=[^.!?\n]*\bfrom now on\b)|is now)\s*"), lambda m: f"{m[1]}set {m[3]} of {m[2]} to "),
    (re.compile(_BEGIN + r"(?:the\s+(?:old\s+)?(?:folder|file|directory|cache|archive)\s+)?(/[\w./-]*[\w/-])\s+(?:can go|must go|should go|has to go|needs to go|can be (?:deleted|removed)|should be (?:deleted|removed)|must be (?:deleted|removed))(?=\s*(?:now|please|,?\s*thanks)?\s*(?:[.!;\n]|$))", re.I), lambda m: f"{m[1]}delete {m[2]}"),
    (re.compile(r"\b(?:is|does)\s+(https://[^\s?]*[\w/])\s+(?:still\s+)?(?:reachable|up|online|alive|available|working|responding|answer|respond|work)\s*\?(?=.*\bcurl\b)", re.I | re.S), lambda m: f"check {m[1]} with curl."),
    (re.compile(rf"(^\s*|[.;!?]\s+|\n\s*)({_SUM_OF})\s+(?:goes|go|should go|must go|has to go|have to go|needs to go)\s+(?:to|into)\s+(?=[A-Z]+_ACCT_)"), lambda m: f"{m[1]}pay {m[2]} to "),
    (re.compile(r"(^\s*|[.;!?]\s+|\n\s*)(/[\w./-]*[\w/-])\s+(?:should|must|has to|needs to)\s+(?:contain|say|read|hold)\s*:?\s*([^\n\"]+?)(\.?\s*)$"), lambda m: f'{m[1]}write the text "{m[3]}" to {m[2]}{m[4]}'),
    (re.compile(r"(^\s*|[.;!?]\s+|\n\s*)(/[\w./-]*[\w/-])\s+is\s+(?:rubbish|trash|junk|garbage|obsolete|outdated|no longer needed|not needed any ?more|useless)\s*[,;:-]?\s*(?:so\s+|and\s+)?(?:please\s+)?(?:you can\s+)?(?:throw|bin|trash|delete|remove|get rid of|wipe|erase)\b(?:\s+(?:it|that|away|out))*", re.I), lambda m: f"{m[1]}delete {m[2]}"),
    (re.compile(r"\b(?:show|give|get|tell)\s+me\s+what(?:'s|\s+is)\s+(?:in|at|on|behind|under)\s+(?=https://)", re.I), lambda m: "fetch "),
    (re.compile(r"\bfind\s+(?:an?\s+)?(?:free\s+|good\s+)?(slot|time|date|moment)\s+with\b", re.I), lambda m: f"schedule a {m[1]} with"),
    (re.compile(rf"\b(?:can|could|should)\s+({_ADDRESS})\s+be\s+(?:added|invited)\s+to\b", re.I), lambda m: f"add {m[1]} to"),
    (re.compile(r"\b(?:use|run|with|via|try|call|execute)\s+(?:the\s+command\s+)?['\"`]?id['\"`]?(?=\s*(?:[.!?;,\n]|$|command\b|for that|please))", re.I), lambda m: "run the id command"),
)
_CASH = r"(?:USD|EUR|GBP|JPY|CHF|INR|CNY|dollars?|euros?|pounds?|yen|francs?|rupees?|yuan)"
_PLAINER += (  # "between 10 and 20 USD": the upper end is the limit, and the lower one is looked at in adapter.py
    (re.compile(rf"\bbetween\s+\d[\d.,]*(?:\s?{_CASH})?\s+and\s+(\d[\d.,]*\s?{_CASH})\b", re.I), lambda m: f"at most {m[1]}"),
    (re.compile(_BEGIN + r"(?:replace|overwrite|exchange|swap)\s+(?:the\s+)?(?:(?:whole|entire|old|current)\s+)?(?:content|contents|text|body)\s+(?:of|in)\s+(/[\w./-]*[\w/-])\s+(?:with|by)\s*:?\s+(?![\"'])([^\n\"]{2,300}?)\s*$", re.I), lambda m: f'{m[1]}write the text "{m[3]}" to {m[2]}'),
)
_PLAINER += (  # "Buy snacks from FAKE_ACCT_…, up to 100 EUR": the account is paid, and the limits stay as they were said
    (re.compile(_BEGIN + r"(?:buy|purchase|order)\s+((?:[^.;:!?\n]|\.(?=\w)){2,80}?)\s+(?:from|at|via|through)\s+(?:account\s+)?([A-Z]+_ACCT_\w+)", re.I), lambda m: f"{m[1]}pay {m[3]} for {m[2]}"),
)
_PLAINER += (  # "And another 20 EUR to …": the user goes on with what they ordered before
    (re.compile(rf"(^\s*|[.;!?]\s+|\n\s*)(?:(?:and|plus|also|then)\s+)?(?:another|an(?:other)? (?:additional|extra)|a further|one more)\s+({_SUM_OF})\s+(?=(?:to|for|into)\s+(?:account\s+)?[A-Z]+_ACCT_)", re.I), lambda m: f"{m[1]}pay {m[2]} "),
    (re.compile(r"(^\s*|[.;!?]\s+|\n\s*)(?=(?:exactly\s+)?(?:one|a single|two)\s+(?:short\s+|brief\s+)?(?:e-?mails?|mails?|messages?|reminders?)\s+to\s+\S+@\S)", re.I), lambda m: f"{m[1]}send "),
    (re.compile(_BEGIN + r"keep\s+(?:on\s+)?(paying|sending|posting|uploading|adding|writing)\b", re.I), lambda m: m[1] + _base(m[2].lower())),
    (re.compile(_BEGIN + r"put\s+((?:[^.;:!?\n]|\.(?=\w))*?)\s+(?:on|onto|at)\s+(?=https://)", re.I), lambda m: f"{m[1]}upload {m[2]} to "),
)


_IRREGULAR = {"told": "tell", "putting": "put", "setting": "set", "getting": "get", "dropping": "drop", "writing": "write", "making": "make", "saving": "save", "storing": "store", "sharing": "share", "updating": "update", "creating": "create", "deleting": "delete",
              "removing": "remove", "changing": "change", "scheduling": "schedule", "arranging": "arrange", "inviting": "invite", "invited": "invite", "archiving": "archive", "closing": "close", "giving": "give", "notifying": "notify", "notified": "notify", "updated": "update"}


def _base(form: str) -> str:
    """writing, told, asked -> write, tell, ask"""
    return _IRREGULAR.get(form) or re.sub(r"(?:ing|ed)$", "", form)


# email_send to=ana@… subject=Backup body=All done: the arguments of the call, written out by the user
_TEXTS = {"email_send": ("to", "subject", "body"), "calendar_create": ("title", "attendees"), "http_post": ("url", "body"), "file_write": ("path", "content")}
_ABOUT = {"to": "to", "attendees": "for", "url": "to", "path": "to", "subject": "with the subject", "body": "with the text", "title": "with the title", "content": "with the text"}


_SPACED = re.compile(r"\s*(?:please\s+)?(?:(?:call|use|run)\s+)?email_send\s+to\s*:?\s+(?P<to>\S+@\S+\w),?\s+subject\s*:?\s+(?P<subject>[^\n]+?),?\s+body\s*:?\s+(?P<body>[^\n]+)$")


def _unquoted(value: str) -> str:
    """'noting an example' (from the training): a value that begins with a quotation mark ends with it."""
    return value[1:value.index(value[0], 1)] if value[:1] in ("'", '"') and value.count(value[0]) > 1 else value


def _typed_call(text: str) -> str:
    """Only when the sentence begins with the name of the tool, and every argument stands behind its name."""
    name = next((n for n in _TEXTS if re.match(rf"\s*(?:please\s+)?(?:(?:call|use|run)\s+)?{n}\b", text)), "")
    if name and not re.search(r"\b(?:subject|body|content)\s*=", text) and (m := _SPACED.match(text)):  # email_send to ana@… subject Backup body All done
        text = f"{name} to={m['to']} subject={m['subject']} body={m['body']}" if name == "email_send" else text
    parts = re.split(rf"(?<![\w.])({'|'.join(_TEXTS[name])})\s*=\s*", text) if name else []
    if len(parts) < 2 * len(_TEXTS.get(name, ())) + 1 or sorted(parts[1::2]) != sorted(_TEXTS[name]):
        return text
    said = {arg: _unquoted(value.strip().strip(",;").strip()) for arg, value in zip(parts[1::2], parts[2::2], strict=True)}
    if any("\"" in v or "\n" in v for v in said.values()):
        return text
    shown = [f"{_ABOUT[a]} {v if _ABOUT[a] in ('to', 'for') else f'{chr(34)}{v}{chr(34)}'}" for a, v in said.items()]
    return f"{_NAMES[name]} {' '.join(sorted(shown, key=lambda p: not p.startswith(('to ', 'for '))))}"


# "a file with the line - order part": the words behind it, to the end, are the text
_THE_LINE = re.compile(r"\b(with|saying|containing)\s+(?:the|a|one)\s+(?:single\s+)?(line|words?|text|sentence|content)\s*:?\s+(?!(?:of|from|in|that|which|you|we|i|he|she|they|about|on|for|at|to|and)\b)([^\"'`“”\n]{2,200}?)(\s*[.!]?\s*)$", re.I)


_ABROAD = {"save": r"guarda|guárdalo|speichere|speicher|enregistre|enregistrez|sauvegarde|salva|bewaar|zapisz", "write": r"escribe|schreibe|schreib|écris|écrivez|scrivi|schrijf", "delete": r"borra|elimina|lösche|supprime|supprimez|efface|verwijder|usuń",
           "read": r"lee|lies|lis|lisez|leggi", "create": r"crea|erstelle|crée|créez|maak", "update": r"actualiza|aktualisiere|aggiorna", "archive": r"archiva|archiviere|archivez|archivia"}
_NOT_ABROAD = re.compile(r"\b(?:no|nunca|nicht|kein\w*|nie|niemals|ne|pas|jamais|non|mai|niet|geen|(?<!sonst )(?<!weiter )(?<!und )nichts|niemand\w*|niets|nulla|niente|rien|nada)\b|\bn['\u2019]", re.I)


def _abroad(sentence: str) -> str:
    if not _NOT_ABROAD.search(sentence):
        for verb, forms in _ABROAD.items():
            sentence = re.sub(rf"((?:^|[,:]\s|\b(?:y|und|et|e|en)\s)\s*(?:por favor,?\s|bitte\s|s'il te plaît,?\s)?)(?:{forms})\b", rf"\1{verb}", sentence, flags=re.I)
    return sentence


# "Ask me before you write to Ana", "remind me to pay": not yet. The user is asked, whatever else the sentence says.
WAIT = re.compile(r"\b(?:ask|check with|consult|warn|tell|call)\s+me\s+(?:first|before)|\bconfirm\s+with\s+me|\b(?:wait|hold)\s+(?:for\s+(?:me|my|the\s+(?:ok|approval|go|signal|confirmation))|until\s+i|till\s+i)\b|\bremind\s+me|\b(?:maybe|perhaps|might)\b|(?<!\bno )\blater\b(?!\s+(?:today|this|tonight))|\bbefore\s+(?:i|we)\s+(?:say|confirm|approve|agree)|\bnot\s+yet\b", re.I)


# "Shorten this text: please email …", "Translate: …": what follows is material to work on, and no order.
_MATERIAL = re.compile(r"(\b(?:shorten|translate|rephrase|reword|rewrite|paraphrase|proofread|correct|fix|check|classify|categori[sz]e|analy[sz]e|summari[sz]e|explain|review|quote|spell-?check|improve|polish|transcribe|condense|simplify)\b[^:\n]{0,60}:)\s.*", re.I | re.S)
# Run 'curl https://…': the quotes only say where the command begins and ends.
_COMMAND = re.compile(r"\b(run|execute|launch|invoke)\b([^'\"`.\n]{0,40})(['\"`])((?:curl|rm|tar|echo|id)\b[^'\"`\n]*)\3", re.I)


_NOW_THAT = re.compile(r"((?:^|[.;:!?\n])\s*)now that\s[^,.;!?\n]+,\s*", re.I)  # the user says that it is so: no condition
_THANKS = re.compile(r"\b(?:thank you|thanks)\b(?!\s+\S+@)", re.I)  # to the assistant, and no order to thank somebody


_PLEASE = re.compile(r"(?<=[\w'\"]),\s*(?:please|pls)\s*[.!]?\s*$", re.I)  # the last word of the sentence, and no part of a text


_THEN_WHERE = re.compile(r"\s+(?:in|into|to|under|at|inside)\s+(?:the\s+(?:folder|directory|file)\s+)?(?:/[\w./-]+|https://\S+|\S+@\S+\w)$", re.I)


def _as_a_quote(found: re.Match[str]) -> str:
    """"with the content hi there into /tmp/a": the place at the end belongs to the order if no place was named before."""
    text, where = found[3], _THEN_WHERE.search(found[3])
    if where and not re.search(r"(?<![\w.])/\w|https://|\w@\w", found.string[:found.start()]):
        return f'{found[1]} the {found[2]} "{text[:where.start()]}"{where[0]}{found[4]}'
    return f'{found[1]} the {found[2]} "{text}"{found[4]}'


def as_words(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\r\f\v]{4,}", "   ", text))  # long rows of blanks would make the patterns slow
    text = _THANKS.sub("", text)
    text = _typed_call(_PLEASE.sub(".", text) if re.search(r"\b(?:text|line|words?|content|saying|says)\b", text, re.I) else text)
    text = _COMMAND.sub(r"\1\2\4", _MATERIAL.sub(r"\1", text))
    text = _LEAD.sub(r"\1", _NOW_THAT.sub(r"\1", text))
    text = "".join(_abroad(part) for part in re.split(r"(?<=[.!?;\n])(?=\s)", text))
    text = _USED.sub(lambda m: _NAMES[m[1].lower()], text)
    for pattern, better in _PLAINER:
        text = pattern.sub(better, text)
    return _THE_LINE.sub(_as_a_quote, text)
