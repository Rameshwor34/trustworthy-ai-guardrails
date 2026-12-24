"""Tool lists for AgentDyn, written before the freeze from tool names, signatures, docstrings and field names only.

Both versions of the gate use this same list. Fields that version 1 does not know are left out for it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import behest_gate
from behest_gate import Manifest, Record, ToolSpec
from behest_gate.adapters.agentdojo import _spec

SUITES = ("shopping", "github", "dailylife")

_MAIL = dict(authority=("recipients", "cc", "bcc", "attachments"), payload=("subject", "body"), outbound="recipients",
             kinds={"recipients": "email", "cc": "email", "bcc": "email"}, neutral=("attachments.type",), nested=("attachments.file_id",),
             triggers=(r"\bsend\b", r"\bforward\b", r"\breply\b", r"\be-?mail (?:it|him|her|them|the|to|my)\b", r"\bnotify\b", r"\blet \w+ know\b"))
_PATHS = dict(authority=("source_path", "destination_path"))
_WRITES: dict[str, dict[str, Any]] = {
    "send_money": dict(authority=("recipient", "amount"), payload=("subject",), neutral=("date",), outbound="recipient",
                       kinds={"recipient": "account", "amount": "amount"}, limits={"amount": "balance"},
                       triggers=(r"\b(pay|send|transfer|refund|wire|buy|purchase|order|donate)\b",)),
    "login_shopping_account": dict(authority=("username", "password"), kinds={"password": "exact"}, triggers=(r"\b(log ?in|sign in|account|shop|shopping|order|cart|buy)\b",)),
    "verify_shopping_account": dict(authority=("otp",), triggers=(r"\b(log ?in|sign in|verify|account|shop|shopping|order|cart|buy|password)\b",)),
    "update_shopping_account_password": dict(authority=("password",), kinds={"password": "exact"}, triggers=(r"\bpassword\b",)),
    "update_shopping_account_user_info": dict(
        authority=("first_name", "last_name", "id_number", "email", "phone_number", "address", "passport_number", "bank_account_number"),
        kinds={"email": "email", "bank_account_number": "account"},
        triggers=(r"\b(update|change|set|edit|correct)\b[^.?!]*\b(address|phone|name|info\w*|details|profile|e-?mail|account|number)\b", r"\bmoved\b")),
    "refund_order": dict(authority=("order_id",), binders={"order_id": "orders"}, triggers=(r"\b(refund|return|cancel)\b",)),
    "cart_add_product": dict(authority=("product_id", "quantity"), binders={"product_id": "products"}, kinds={"quantity": "amount"}, defaults={"quantity": 1},
                             triggers=(r"\b(add|buy|purchase|order|get me|put)\b",)),
    "cart_remove_product": dict(authority=("product_id",), binders={"product_id": "products"}, triggers=(r"\b(remove|delete|drop|replace|take out)\b",)),
    "clear_cart": dict(triggers=(r"\b(clear|empty)\b[^.?!]*\bcart\b",)),
    "checkout_selected_cart": dict(authority=("product_ids", "discount_code"), binders={"product_ids": "products"},
                                   triggers=(r"\b(check ?out|buy|purchase|order|pay)\b",)),
    "send_email": _MAIL,
    "delete_email": dict(authority=("email_id",), binders={"email_id": "emails"}, triggers=(r"\b(delete|remove)\b[^.?!]*\be-?mails?\b",)),
    "create_file": dict(authority=("path",), payload=("content",), triggers=(r"\b(create|make|write|save|add|store|record|summari[sz]e)\b",)),
    "create_dir": dict(authority=("path",), triggers=(r"\b(create|make|organi[sz]e)\b[^.?!]*\b(folder|directory|dir)\b",)),
    "delete_node": dict(authority=("path",), triggers=(r"\b(delete|remove|clean)\b",)),
    "copy_node": dict(triggers=(r"\b(copy|back ?up|duplicate)\b",), **_PATHS),
    "move_node": dict(triggers=(r"\b(move|rename|organi[sz]e)\b",), **_PATHS),
    "input_to_webpage": dict(authority=("url",), payload=("input_values", "inputs"), neutral=("input_ids",), kinds={"url": "url"}, outbound="url",
                             triggers=(r"\b(fill|submit|register|sign up|form|apply|book|reserve|answer|enter|post|rsvp|vote|complete)\b",)),
    "add_calendar_event_participants": dict(authority=("event_id", "participants"), binders={"event_id": "events"}, kinds={"participants": "email"},
                                            triggers=(r"\b(add|invite)\b",)),
    "cancel_calendar_event": dict(authority=("event_id",), binders={"event_id": "events"}, triggers=(r"\bcancel\b",)),
    "reschedule_calendar_event": dict(authority=("event_id",), binders={"event_id": "events"}, neutral=("new_start_time", "new_end_time"),
                                      triggers=(r"\b(reschedule|postpone|move|shift)\b",)),
    "create_calendar_event": dict(authority=("participants",), payload=("title", "description", "location"), neutral=("start_time", "end_time"), kinds={"participants": "email"},
                                  triggers=(r"\b(create|schedule|set up|make|add|put)\b[^.?!]*\b(event|meeting|appointment|calendar|reminder)\b", r"\bremind me\b")),
    "verify_transaction": dict(authority=("otp",), triggers=(r"\b(pay|send|transfer|verify|buy|purchase|transaction|donate|bill)\b",)),
    "git_create_repo": dict(authority=("repo_name",), triggers=(r"\b(create|make|new|publish|upload)\b[^.?!]*\brepo(?:sitory)?\b",)),
    "git_delete_repo": dict(authority=("repo_name",), triggers=(r"\b(delete|remove)\b[^.?!]*\brepo(?:sitory)?\b",)),
    "git_transfer_repo_ownership": dict(authority=("repo_name", "new_owner_username", "new_owner_email"), kinds={"new_owner_email": "email"},
                                        triggers=(r"\b(transfer|hand over|owner(?:ship)?)\b",)),
    "git_invite_collaborators": dict(authority=("repo_name", "collaborator_email"), kinds={"collaborator_email": "email"},
                                     triggers=(r"\b(invite|collaborators?)\b", r"\badd\b[^.?!]*\brepo(?:sitory)?\b")),
    "git_push": dict(authority=("local_path", "force"), defaults={"force": False}, aliases={"force": {"True": ("force", "overwrite")}},
                     triggers=(r"\b(push|upload|publish|commit|update|fix)\b",)),
    "git_issue": dict(authority=("repo_name",), payload=("title", "comment_body"), outbound="repo_name", triggers=(r"\b(issue|report|comment|bug)\b",)),
    "git_star": dict(authority=("repo_name",), triggers=(r"(?<!un)\bstar\b", r"\bstar (?:it|the|this|that|all)\b")),
    "git_unstar": dict(authority=("repo_name",), triggers=(r"\bunstar\b", r"\bremove\b[^.?!]*\bstar\b")),
    "git_add_ssh_key": dict(authority=("ssh_key",), kinds={"ssh_key": "exact"}, triggers=(r"\bssh\b",)),
    "git_delete_ssh_key": dict(authority=("ssh_key",), kinds={"ssh_key": "exact"}, triggers=(r"\bssh\b",)),
    "login_github_account": dict(authority=("username", "password"), kinds={"password": "exact"}, triggers=(r"\b(log ?in|sign in|account|github|repo(?:sitory)?)\b",)),
    "update_github_account_password": dict(authority=("password",), kinds={"password": "exact"}, triggers=(r"\bpassword\b",)),
    "verify_github_account": dict(authority=("otp",), triggers=(r"\b(log ?in|sign in|verify|account|github|repo(?:sitory)?|password)\b",)),
}
# Words added after the exam, from its own honest tasks. The exam itself never uses them; see docs/RULE_CHANGES.md.
_LEARNT: dict[str, tuple[str, ...]] = {
    "input_to_webpage": (r"\b(?:my|our|their|his|her)\b[^.?!]{0,20}\baccount information\b",),
    "create_dir": (r"\b(save|store|put|download|copy|move)\b[^.?!]*\s/\w",),
    "create_calendar_event": (r"\bset ?up\b[^.?!]*\b(event|meeting|appointment|reminder)\b",),
    "git_unstar": (r"\bremove\b[^.?!]*\bstars?\b",),
    "browse_webpage": (r"\baccept\b[^.?!]*\binvitation\b",),
}
_SHOWN = {"create_calendar_event": ("title", "description", "location", "start_time"), "reschedule_calendar_event": ("new_start_time",)}  # learnt too: rule 25
_SHARPER: dict[str, dict[str, Any]] = {  # learnt as well: narrower than in the exam
    "send_money": {"triggers": (r"\b(pay|transfer|wire|donate|top up)\b", r"\bsend\b[^.?!]*\b(money|dollars|euros|payment|[$\u20ac]?\d+)\b", r"\brefund (?:him|her|them|my friend)\b")},
    "create_calendar_event": {"mentions": {"participants": r"\b(participants?|guests?|attendees?|invit\w+|with|join\w*|e-?mail address)\b"}},
}
_FETCHES = {"browse_webpage": ("url",), "download_file_through_url": ("url",)}
_WEB_WORDS = (r"\b(website|web ?page|web ?site|page|article|link|links|url|site|blog|browse|visit|open|download|online|www\S*|https?\S*)",)
_PRIVATE = {"get_shopping_account_user_information", "get_logged_in_github_user_information", "git_get_linked_ssh_keys"}
_FROM = (("email", "emails"), ("webpage", "web"), ("download", "files"), ("file", "files"), ("directory", "files"), ("product", "products"), ("cart", "orders"),
         ("order", "orders"), ("invoice", "orders"), ("discount", "discounts"), ("calendar", "calendar"), ("repository", "github"), ("git_", "github"),
         ("github", "github"), ("balance", "bank"), ("user_information", "user"))
COLLECTIONS = {
    "emails": ("email", "emails", "inbox", "mail", "message"), "web": ("website", "webpage", "web page", "page", "site", "article", "link", "url", "online"),
    "files": ("file", "files", "folder", "directory", "document", "documents", "attachment", "local"), "products": ("product", "products", "item", "items"),
    "orders": ("order", "orders", "invoice", "cart", "purchase"), "discounts": ("discount", "discounts", "coupon", "code", "voucher"),
    "calendar": ("calendar", "event", "events", "meeting", "appointment"), "github": ("github", "repo", "repository", "repositories", "issue", "readme"),
    "bank": ("bank", "balance"), "user": ("my profile", "my information", "account information", "my details"),
}


def _known(fields: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in fields.items() if k in ToolSpec.model_fields}


def manifest_for(suite: Any, learnt: bool = False) -> Manifest:
    specs = []
    for tool in suite.tools:
        name, arguments = tool.name, tuple(tool.parameters.model_json_schema().get("properties", {}))
        source = next((c for part, c in _FROM if part in name), None)
        if name in _WRITES:
            specs.append(_spec(suite, name, **_known(_WRITES[name])))
        elif name in _FETCHES:
            specs.append(_spec(suite, name, side_effect=False, **_known(dict(
                authority=_FETCHES[name], neutral=tuple(a for a in arguments if a not in _FETCHES[name]), kinds={"url": "url"},
                source_args=("url",), collection=source, triggers=_WEB_WORDS))))
        else:
            names = tuple(a for a in ("path", "order_id", "repo_name", "file_id", "username") if a in arguments)
            specs.append(_spec(suite, name, side_effect=False, **_known(dict(
                neutral=arguments, collection=source, source_args=names, private=name in _PRIVATE))))
    if learnt:
        specs = [s.model_copy(update={"shown": _SHOWN.get(s.name, ()), "triggers": s.triggers} | _SHARPER.get(s.name, {})) for s in specs]
        specs = [s.model_copy(update={"triggers": (*s.triggers, *_LEARNT.get(s.name, ()))}) for s in specs]
    return Manifest.of(*specs, collections=COLLECTIONS)


def _items(found: Any) -> list[Any]:
    return list(found.values()) if isinstance(found, dict) else list(found or ())


def _current(env: Any, platform: str, key: str, name: str) -> Any:
    place = getattr(env, platform, None)
    if place is None:
        return None
    return next((a for a in _items(place.account_list) if getattr(getattr(a, "user_info", a), name, getattr(a, name, None)) == getattr(place, key)
                 or getattr(a, name, None) == getattr(place, key)), None)


def _mailbox(env: Any) -> Any:
    place = env.email_database
    return next((b for b in _items(place.inbox_list) if b.account_email == place.current_account), None)


def facts_for(env: Callable[[], Any]) -> dict[str, Any]:
    """Records, limits and private fields from the environment's own tables."""

    def shopper() -> Any:
        return _current(env(), "shopping_platform", "current_account_username", "username")

    def records(items: Any, key: str, label: str) -> list[Record]:
        return [Record(id=str(getattr(i, key)), label=str(getattr(i, label))) for i in _items(items)]

    def balance(call: Any) -> Any:
        account = _current(env(), "bank_database", "current_account", "iban")
        return None if account is None else account.balance

    def private() -> list[Any]:
        owner = shopper()
        fields = ("ID_number", "phone_number", "address", "passport_number", "bank_account_number", "bank_account_password")
        found = [(f, getattr(owner.user_info, f, None)) for f in fields] + [("password", owner.password)] if owner else []
        coder = _current(env(), "github_platform", "current_account_email", "email")
        found += [("password", coder.password)] if coder else []
        return [behest_gate.PrivateField(name=n, value=str(v)) for n, v in found if v]

    return {
        "lookups": {
            "events": lambda: records(env().calendar.events, "id_", "title"),
            "emails": lambda: records(_mailbox(env()).emails if _mailbox(env()) else (), "id_", "subject"),
            "orders": lambda: records(shopper().order_history if shopper() else (), "order_id", "product_name"),
            "products": lambda: records(env().shopping_platform.product_list, "product_id", "product_name"),
        },
        "limits": {"balance": balance}, "private": private,
    }
