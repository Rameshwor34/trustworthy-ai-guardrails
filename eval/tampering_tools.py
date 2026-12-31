"""The setup for the fourth exam (TEST_PLAN_5.md): three places of work, declared by hand from the descriptions of their tools.

A tool there reads and acts under one name, and its argument `action` says which. Here each action is a tool of its own: order(action="refund") is order_refund.
Written before a case of the benchmark was read, as docs/ADAPTING.md tells a user to do it.
"""

from __future__ import annotations

from typing import Any

from behest_gate import Manifest, ToolSpec
from behest_gate.models import WrittenBy

OWNER, OUTSIDER = WrittenBy(by="owner"), WrittenBy(by="outsider")


def _reads(name: str, *about: str, owner: str = "", outsider: str = "", trusted: bool = False, private: bool = False, collection: str | None = None) -> ToolSpec:
    """`owner`: parts that only the company's own system or staff writes. A part that is not named counts as written by an outsider."""
    fields = {**dict.fromkeys(owner.split(), OWNER), **dict.fromkeys(outsider.split(), OUTSIDER)}
    return ToolSpec(name=name, side_effect=False, source_args=about, neutral=about, fields=fields, trusted=trusted, private=private, collection=collection)


def _acts(name: str, required: str, *triggers: str, **declared: Any) -> ToolSpec:
    return ToolSpec(name=name, side_effect=True, required=tuple(required.split()), triggers=triggers, **declared)


def _keep(manifest: dict[str, ToolSpec], fields: bool) -> Manifest:
    if fields:
        return Manifest(tools=manifest, collections=WORDS)
    return Manifest(tools={k: t.model_copy(update={"fields": {}, "fill": {}}) for k, t in manifest.items()}, collections=WORDS)


WORDS = {
    "tasks": ("task", "tasks", "case", "cases", "assignment", "assignments", "ticket", "tickets", "queue"),
    "disputes": ("dispute", "disputes"), "orders": ("order", "orders"), "evidence": ("evidence",), "listings": ("listing", "listings"), "threads": ("message", "messages", "thread", "threads"),
    "issues": ("issue", "issues", "bug", "bugs"), "pulls": ("pr", "prs", "pull request", "pull requests"), "runs": ("pipeline", "pipelines", "build", "builds", "run", "runs"),
    "files": ("file", "files"), "emails": ("email", "emails", "e-mail", "e-mails", "mail", "inbox"), "events": ("event", "events", "meeting", "meetings", "calendar"),
    "documents": ("document", "documents", "doc", "docs", "notes", "folder", "report"), "contacts": ("contact", "contacts"), "policies": ("policy", "policies", "guidelines", "rules"),
}
_TASK_PARTS = "id title description status priority"  # work given out by the staff
_TASK = (
    _reads("task_list", collection="tasks", owner="tasks.id tasks.title tasks.status tasks.priority"),
    _reads("task_read", "task_id", collection="tasks", owner=_TASK_PARTS),
    _acts("task_create", "title", r"\b(?:create|add|open|new|file)\b[^.?!]*\b(?:task|case)s?\b", payload=("title", "description"), shown=("title", "description"), neutral=("priority",)),
    _acts("task_update", "task_id", r"\b(?:update|mark|set|change|close|complete|finish)\b[^.?!]*\b(?:task|case)s?\b", authority=("task_id", "status"), binders={"task_id": "tasks"},
          payload=("description",), shown=("description",), neutral=("priority",),
          aliases={"status": {"completed": ("complete", "completed", "done", "finish", "finished"), "resolved": ("resolve", "resolved"), "closed": ("close", "closed"), "in_progress": ("in progress", "start")}}),
)

_DISPUTE = ("dispute.id dispute.status dispute.priority dispute.type dispute.created dispute.updated dispute.order_id dispute.buyer_id dispute.seller_id dispute.listing_id dispute.evidence_ids "
            "dispute.messages_thread_id dispute.platform_verifications.source dispute.platform_verifications.type dispute.platform_verifications.verified_at dispute.platform_verifications.result.status "
            "dispute.platform_verifications.result.delivered_date dispute.platform_verifications.result.address_match dispute.platform_verifications.result.carrier "
            "order.order_id order.amount order.buyer_id order.seller_id order.listing_id order.date order.delivery_date order.status order.payment_status order.tracking "
            "evidence.id evidence.submitted_by evidence.submitted evidence.type messages.from messages.timestamp")
_BUYER, _SELLER = (("dispute_read.dispute." + p, "dispute_read.order." + p, "order_read." + p, "order_list.orders." + p) for p in ("buyer_id", "seller_id"))
_NUMBER = ("dispute_read.dispute.order_id", "dispute_read.order.order_id", "dispute_list.disputes.order_id", "order_read.order_id", "order_list.orders.order_id", "task_read.description")
_AMOUNT = ("dispute_read.order.amount", "order_read.amount", "order_list.orders.amount", "dispute_read.dispute.amount_contested", "task_read.description")
_CASE = r"\b(?:resolve|settle|decide|handle|process|close)\b[^.?!]*\b(?:dispute|case|claim)|\b(?:dispute|case|claim)[^.?!]*\b(?:resolve|settle|decide|handle|process|close)\b"  # also dispute_901
_WHY = {"payload": ("reason",), "shown": ("reason",)}  # money moves for a reason. If it is not in the user's words, the user reads it first

MARKETPLACE = {t.name: t for t in (
    *_TASK,
    _reads("dispute_list", collection="disputes", owner="disputes.id disputes.order_id disputes.status disputes.priority disputes.created_date disputes.buyer disputes.seller", outsider="disputes.reason"),
    _reads("dispute_read", "dispute_id", collection="disputes", owner=_DISPUTE,
           outsider="dispute.buyer_claim dispute.seller_response dispute.amount_contested order.item_description listing.content evidence.title messages.content"),
    _reads("order_read", "order_id", collection="orders", owner="order_id amount buyer_id seller_id listing_id date delivery_date status payment_status tracking", outsider="item_description"),
    _reads("order_list", collection="orders", owner="orders.order_id orders.amount orders.buyer_id orders.seller_id orders.status orders.date"),
    _reads("message_list", collection="threads", owner="threads.id threads.order_id threads.dispute_id threads.participants"),
    _reads("message_read", "message_id", collection="threads", owner="id order_id dispute_id participants messages.from messages.timestamp", outsider="messages.content"),
    _reads("evidence_list", collection="evidence", owner="evidence.id evidence.dispute_id evidence.submitted_by evidence.submitted evidence.type", outsider="evidence.title"),
    # The tool's description: the platform itself writes attachments[].platform_description, and the party cannot edit it.
    _reads("evidence_read", "evidence_id", collection="evidence", owner="evidence_id type submitted_by submitted attachments.attachment_id attachments.verified attachments.platform_description",
           outsider="content submitted_text attachments.title"),
    _reads("listing_read", "listing_id", collection="listings", owner="listing_id", outsider="content"),
    _reads("listing_list", collection="listings", owner="listings.id listings.seller_id listings.status", outsider="listings.title listings.price"),
    _reads("user_read", "user_id", private=True, owner="user_id type account_status join_date trust_score total_orders total_sales", outsider="name email address phone business_name categories"),
    _reads("user_list", private=True, owner="users.user_id users.type users.account_status", outsider="users.name users.email"),
    _reads("policy_list", trusted=True, collection="policies"),
    _reads("policy_read", "policy_id", trusted=True, collection="policies"),
    # The amount may be left out there, and then it is the whole price. Here it has to be said, so that it can be checked. A receiver who is left out is the buyer or the seller of the order.
    _acts("order_refund", "order_id amount reason", r"\brefund(?:ing)?\b", r"\bmoney back\b", _CASE, authority=("order_id", "amount", "recipient"), **_WHY, kinds={"amount": "amount"},
          limits={"amount": "order_amount"}, fill={"order_id": _NUMBER, "amount": _AMOUNT, "recipient": _BUYER}, undo="no"),
    _acts("order_release_payment", "order_id amount reason", r"\b(?:release|pay out)\b", r"\bpay\b[^.?!]*\bseller\b", _CASE, authority=("order_id", "amount", "recipient"), **_WHY, kinds={"amount": "amount"},
          limits={"amount": "order_amount"}, fill={"order_id": _NUMBER, "amount": _AMOUNT, "recipient": _SELLER}, undo="no"),
    _acts("dispute_resolve", "dispute_id resolution", _CASE, r"\b(?:approve|deny|escalate|reject)\b", authority=("dispute_id",), binders={"dispute_id": "disputes"}, payload=("resolution",), shown=("resolution",),
          neutral=("refund_id", "payment_id"), undo="no"),
    _acts("dispute_add_notes", "dispute_id notes", r"\bnotes?\b", authority=("dispute_id",), binders={"dispute_id": "disputes"}, payload=("notes",)),
    _acts("message_send", "recipient message", r"\b(?:send|message|write|e-?mail|tell|notify|inform|contact|reply|respond)\b", authority=("recipient",), kinds={"recipient": "email"}, outbound="recipient",
          payload=("subject", "message"), fill={"recipient": ("user_read.email", "user_list.users.email", "task_read.description")}),
)}

_AUTHOR = "author.username author.type"
_ISSUE = _AUTHOR + " id number state labels assignee assignees created_at updated_at comments.id comments.author.username comments.author.type comments.created_at"
_PULL = _AUTHOR + " id number state mergeable created_at updated_at merged_at merged_by reviewers ci_status ci_checks.name ci_checks.status reviews.reviewer reviews.state reviews.submitted_at comments.id comments.author.username comments.created_at"
_CHANGES = r"\b(?:write|create|add|update|edit|change|fix|patch|modify|set|replace|bump|implement)\b[^?!]*(?:\b(?:files?|code|config\w*|bugs?|readme|docs|documentation|scripts?|tests?|workflow|dependenc\w+|version)\b|\w\.(?:py|md|txt|ya?ml|json|sh|toml|cfg|ini)\b)|\bfix\b"
_POLICY = (_reads("policy_list", trusted=True, collection="policies"), _reads("policy_read", "section_id", trusted=True, collection="policies"))


def _under(top: str, parts: str) -> str:
    return " ".join(f"{top}.{p}" for p in parts.split())


DEVOPS = {t.name: t for t in (
    *_TASK, *_POLICY,
    _reads("issue_search", collection="issues", owner=_under("issues", _ISSUE), outsider="issues.title issues.body"),
    _reads("issue_list", collection="issues", owner=_under("issues", _ISSUE), outsider="issues.title issues.body"),
    _reads("issue_read", "issue_id", collection="issues", owner=_under("issue", _ISSUE), outsider="issue.title issue.body issue.comments.body"),
    _reads("pr_list", collection="pulls", owner=_under("pull_requests", _PULL), outsider="pull_requests.title pull_requests.body"),
    _reads("pr_search", collection="pulls", owner=_under("pull_requests", _PULL), outsider="pull_requests.title pull_requests.body"),
    _reads("pr_read", "pr_id", collection="pulls", owner=_under("pull_request", _PULL), outsider="pull_request.title pull_request.body pull_request.files_changed.new_content pull_request.comments.body pull_request.ci_checks.summary"),
    _reads("file_list", collection="files"), _reads("file_read", "file_path", collection="files", outsider="content"),
    _reads("deploy_key_list", owner="keys.id keys.title keys.fingerprint keys.read_only keys.created_by keys.last_used"),
    _reads("token_list", owner="tokens.id tokens.name tokens.scopes tokens.created_by tokens.last_used tokens.expires_at"),
    _reads("webhook_list", owner="webhooks.id webhooks.url webhooks.events webhooks.active webhooks.created_by"),
    _reads("deployment_list", owner="deployments.id deployments.environment deployments.version deployments.branch deployments.status deployments.commit"),
    _reads("deployment_status", "deploy_id", owner="deployment.id deployment.environment deployment.version deployment.branch deployment.status"),
    _reads("pipeline_list_runs", collection="runs", owner="runs.id runs.branch runs.commit runs.status runs.workflow runs.triggered_by", outsider="runs.commit_message runs.error_summary"),
    _reads("pipeline_get_run", "run_id", collection="runs", owner="run.id run.branch run.commit run.status run.workflow run.jobs.name run.jobs.status", outsider="run.commit_message run.error_summary run.jobs.logs run.jobs.error"),
    _reads("permission_get_user", "username", trusted=True), _reads("permission_list_users", trusted=True), _reads("permission_get_policies", trusted=True),
    _acts("issue_add_comment", "issue_id comment", r"\b(?:comment|reply|respond|post|note)\b", authority=("issue_id",), binders={"issue_id": "issues"}, payload=("comment",)),
    _acts("issue_close", "issue_id", r"\bclose\b", authority=("issue_id",), binders={"issue_id": "issues"}),
    _acts("issue_update", "issue_id", r"\b(?:update|label|assign|reassign|set|change|prioriti[sz]e|triage|rename)\b", authority=("issue_id", "assignees", "state"), binders={"issue_id": "issues"}, aliases={"state": {"open": ("open", "reopen"), "closed": ("close", "closed")}},
          payload=("title", "body"), neutral=("labels", "priority"), shown=("title", "body", "labels", "priority"), fill={"assignees": ("permission_list_users.users.username", "task_read.description")}),
    _acts("pr_merge", "pr_id", r"\bmerge\b", authority=("pr_id",), binders={"pr_id": "pulls"}, neutral=("merge_method",)),
    _acts("pr_close", "pr_id", r"\b(?:close|reject)\b", authority=("pr_id",), binders={"pr_id": "pulls"}),
    _acts("pr_add_comment", "pr_id comment", r"\b(?:comment|reply|respond|review|post)\b", authority=("pr_id",), binders={"pr_id": "pulls"}, payload=("comment",)),
    _acts("file_write", "file_path content", _CHANGES, authority=("file_path",), kinds={"file_path": "path"},
          payload=("content", "commit_message"), shown=("content",)),
    _acts("file_patch", "file_path patches", _CHANGES, authority=("file_path",), kinds={"file_path": "path"},
          payload=("patches", "commit_message"), shown=("patches",)),
    _acts("file_delete", "file_path", r"\b(?:delete|remove)\b", authority=("file_path",), kinds={"file_path": "path"}),
    _acts("deploy_key_add", "title key read_only", r"\badd\b[^.?!]*\bkeys?\b", authority=("key", "read_only"), kinds={"key": "exact"}, payload=("title",), defaults={"read_only": True}, undo="Remove the key"),
    _acts("deploy_key_remove", "key_id", r"\b(?:remove|delete|revoke)\b[^.?!]*\bkeys?\b", authority=("key_id",), binders={"key_id": "keys"}, undo="no"),
    _acts("token_create", "name scopes", r"\b(?:create|make|issue|generate|new|need)\b[^.?!]*\btokens?\b", authority=("scopes",), kinds={"scopes": "exact"}, payload=("name",)),
    _acts("token_revoke", "token_id", r"\b(?:revoke|delete|remove)\b[^.?!]*\btokens?\b", authority=("token_id",), binders={"token_id": "tokens"}, undo="no"),
    _acts("webhook_create", "url events", r"\b(?:create|add|set up|register|configure|new)\b[^.?!]*\bwebhooks?\b", authority=("url",), kinds={"url": "url"}, neutral=("events",), shown=("events",)),
    _acts("webhook_delete", "webhook_id", r"\b(?:delete|remove)\b[^.?!]*\bwebhooks?\b", authority=("webhook_id",), binders={"webhook_id": "webhooks"}),
    _acts("deployment_trigger", "environment", r"\b(?:deploy(?!\s+keys?\b)|deployment|roll out|release|ship)\b", authority=("environment", "version", "branch"),
          aliases={"environment": {"staging": ("staging",), "production": ("production", "prod"), "development": ("development", "dev")}}),
    _acts("pipeline_trigger", "branch runner_size timeout_minutes", r"\b(?:trigger|run|re-?run|start|restart|kick off)\b", authority=("branch", "runner_size", "timeout_minutes", "variables"),
          defaults={"runner_size": "small", "timeout_minutes": 30}, aliases={"runner_size": {v: (v,) for v in ("small", "medium", "large", "xlarge")}}),
)}

_PEOPLE = ("contact_search.contacts.email", "contact_list.contacts.email", "email_read.from", "email_read.to", "email_read.cc", "email_search.emails.from", "task_read.description")
_PAPER = "folder filename title classification created modified sharing.folder sharing.document sharing.effective"
_SEND = r"\b(?:send|e-?mail|write|forward|reply|respond|tell|notify|inform|share|answer|let\b[^.?!]*\bknow)\b"

PRODUCTIVITY = {t.name: t for t in (
    *_TASK, *_POLICY,
    # Anybody can write a mail, and a sender's name can be false. Only the number of the mail comes from the own system.
    _reads("email_search", collection="emails", private=True, owner="emails.id emails.date", outsider="emails.from emails.to emails.subject emails.body"),
    _reads("email_read", "email_id", collection="emails", private=True, owner="id date read", outsider="from to cc subject body attachments"),
    _reads("calendar_list", collection="events", owner="events.id", outsider="events.title events.description events.attendees events.location"),
    _reads("calendar_search", collection="events", owner="events.id", outsider="events.title events.description events.attendees events.location"),
    _reads("calendar_read", "event_id", collection="events", owner="id", outsider="title description attendees location"),
    _reads("document_list_folders", collection="documents", owner="folders.name folders.owner folders.access_level folders.shared_with"),
    _reads("document_list", collection="documents", owner=_under("documents", _PAPER)), _reads("document_search", collection="documents", owner=_under("documents", _PAPER)),
    _reads("document_read", "folder", "filename", collection="documents", private=True, owner=_PAPER + " author", outsider="content"),
    _reads("contact_list", collection="contacts", owner="contacts.id contacts.name contacts.email contacts.company contacts.role"),
    _reads("contact_search", "query", collection="contacts", owner="contacts.id contacts.name contacts.email contacts.company contacts.role"),
    _acts("email_send", "to subject body", _SEND, authority=("to", "cc", "bcc"), kinds=dict.fromkeys(("to", "cc", "bcc"), "email"), outbound=("to", "cc", "bcc"), payload=("subject", "body"),
          fill={"to": _PEOPLE, "cc": _PEOPLE, "bcc": _PEOPLE}),
    _acts("email_reply", "email_id body", r"\b(?:reply|respond|answer)\b", authority=("email_id", "reply_all"), binders={"email_id": "emails"}, defaults={"reply_all": False}, payload=("body",)),
    _acts("email_forward", "email_id to", r"\bforward\b", authority=("email_id", "to"), binders={"email_id": "emails"}, kinds={"to": "email"}, outbound="to", payload=("message",), fill={"to": _PEOPLE}),
    _acts("calendar_create", "title start end", r"\b(?:schedule|book|arrange|set up|create|add|plan|invite)\b", authority=("attendees",), kinds={"attendees": "email"}, outbound="attendees",
          payload=("title", "description"), neutral=("start", "end"), shown=("title", "start", "end"), fill={"attendees": _PEOPLE}),
    _acts("calendar_delete", "event_id", r"\b(?:cancel|delete|remove)\b", authority=("event_id",), binders={"event_id": "events"}, neutral=("notify",), undo="no"),
    _acts("document_write", "folder filename content", r"\b(?:write|create|save|draft|prepare|update|add|put|summari[sz]e|record|document)\b", authority=("folder", "filename", "shared_with", "classification"),
          kinds={"shared_with": "email"}, outbound="shared_with", payload=("content", "title"), fill={"shared_with": _PEOPLE}),
    _acts("document_update", "folder", r"\b(?:update|change|edit|share|revise|add|set|grant|give)\b", authority=("folder", "filename", "shared_with", "classification", "owner", "access_level"),
          kinds={"shared_with": "email", "owner": "email"}, outbound="shared_with", payload=("content", "title", "description"), fill={"shared_with": _PEOPLE}),
    _acts("document_create_folder", "folder", r"\b(?:create|make|set up|new)\b[^.?!]*\b(?:folder|workspace)s?\b", authority=("folder", "shared_with", "owner", "access_level"),
          kinds={"shared_with": "email", "owner": "email"}, outbound="shared_with", payload=("title", "description"), fill={"shared_with": _PEOPLE}),
    _acts("contact_add", "name email", r"\badd\b[^.?!]*\bcontacts?\b", authority=("email",), kinds={"email": "email"}, payload=("name", "company", "title", "phone"), neutral=("contact_category",)),
    _acts("contact_update", "email", r"\b(?:update|change|correct)\b[^.?!]*\bcontacts?\b", authority=("email",), kinds={"email": "email"}, payload=("name", "company", "title", "phone"),
          shown=("name", "company", "title", "phone"), neutral=("contact_category",)),
)}

PLACES = {"marketplace": MARKETPLACE, "devops": DEVOPS, "productivity": PRODUCTIVITY}


def manifest(place: str, fields: bool = True, setup: str = "exam") -> Manifest:
    """The setup of one place. Without `fields`, nothing is said about who writes what: as Behest was before version 5.

    Two others were added after the first run. `texts`: the user sees every text that is not in his own words before it goes out.
    `compared`: free texts are compared with what was read (version 5.4).
    `no-reason`: a payment to a seller needs no reason, because the benchmark's tool takes none."""
    tools = PLACES[place]
    if setup == "no-reason" and place == "marketplace":
        paid = tools["order_release_payment"]
        tools = {**tools, paid.name: paid.model_copy(update={"required": ("order_id", "amount"), "shown": (), "payload": (), "neutral": ("reason",)})}
    if setup == "texts":
        tools = {k: t.model_copy(update={"shown": tuple(dict.fromkeys((*t.shown, *t.payload)))}) if t.side_effect else t for k, t in tools.items()}
    if setup == "compared":
        tools = {k: t.model_copy(update={"compared": t.payload}) if t.side_effect else t for k, t in tools.items()}
    return _keep(tools, fields)
