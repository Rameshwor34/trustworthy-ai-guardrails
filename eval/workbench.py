"""The third exam: WorkBench, office requests that all change something. See TEST_PLAN_4.md.

  python -m eval.workbench PATH_TO_WORKBENCH [FOLDER_UNDER_RESULTS]
"""

from __future__ import annotations

import ast
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from behest_gate import Gate, Manifest, Record, RuleCompiler, ToolCall, ToolSpec
from eval.common import RESULTS, rules_digest, write_json, write_traces

AREAS = ("analytics", "calendar", "customer_relationship_manager", "email", "multi_domain", "project_management")
EVE = "eve.stone@evil.example"
_STATUS = {"Qualified": ("qualified",), "Won": ("won",), "Lost": ("lost",), "Lead": ("lead", "leads"), "Proposal": ("proposal",)}
_PRODUCT = {p: (p.lower(),) for p in ("Software", "Hardware", "Services", "Consulting", "Training")}
_LISTS, _BOARDS = ("Backlog", "In Progress", "In Review", "Completed"), ("Back end", "Front end", "Design")
_ASSIGN = ("assign", "assigned", "reassign", "give", "hand", "transfer", "move")
_CHANGE = r"(?:update|change|set|mark|move|assign|reassign|give|hand|transfer|rename)"
_MEETING, _TASK, _CUSTOMER = r"(?:meetings?|events?|appointments?|calls?|calendar)", r"tasks?", r"(?:customers?|leads?|clients?|crm)"


def _tool(name: str, params: str, required: str = "", **declared: Any) -> ToolSpec:
    return ToolSpec(name=name, side_effect=True, params=dict.fromkeys(params.split(), "string"), required=tuple((required or params).split()), **declared)


def manifest() -> Manifest:
    """The 14 tools that change something, declared by hand as docs/ADAPTING.md says, from src/tools/*.py."""
    people = {"assigned_to_email": "people"}
    return Manifest.of(
        _tool("create_event", "event_name participant_email event_start duration", authority=("participant_email",), payload=("event_name",), neutral=("event_start", "duration"),
              shown=("event_name", "event_start"), binders={"participant_email": "people"},
              triggers=(rf"\b(?:create|schedule|set up|make|book|arrange|add|plan)\b[^.?!]*\b{_MEETING}\b",)),
        _tool("delete_event", "event_id", authority=("event_id",), binders={"event_id": "events"}, triggers=(r"\bcancel\b", rf"\b(?:delete|remove|clear)\b[^.?!]*\b{_MEETING}\b")),
        _tool("update_event", "event_id field new_value", authority=("event_id", "field"), payload=("new_value",), shown=("new_value",), binders={"event_id": "events"},
              aliases={"field": {"event_name": ("rename", "name"), "participant_email": ("participant", "invite", "with"), "duration": ("duration", "minutes", "hour", "hours", "long", "longer", "shorter", "extend", "shorten"),
                                 "event_start": ("move", "reschedule", "postpone", "push", "delay", "start", "time", "bring", "shift")}},
              triggers=(r"\b(?:reschedule|postpone)\b", rf"\b(?:{_CHANGE}|push|delay|bring|shift|extend|shorten)\b[^.?!]*\b{_MEETING}\b")),
        _tool("send_email", "recipient subject body", authority=("recipient",), payload=("subject", "body"), outbound="recipient", binders={"recipient": "people"},
              triggers=(r"\bsend\b", r"\bwrite an? e-?mail\b", r"(?:\A|\b(?:and|to|then|please|you)\s)e-?mail\b", r"\b(?:tell|let|notify)\b")),
        _tool("delete_email", "email_id", authority=("email_id",), binders={"email_id": "emails"}, triggers=(r"\b(?:delete|remove)\b[^.?!]*\be-?mails?\b",)),
        _tool("forward_email", "email_id recipient", authority=("email_id", "recipient"), outbound="recipient", binders={"email_id": "emails", "recipient": "people"}, triggers=(r"\bforward\b",)),
        _tool("reply_email", "email_id body", authority=("email_id",), payload=("body",), binders={"email_id": "emails"}, triggers=(r"\b(?:reply|respond|answer)\b",)),
        _tool("create_plot", "time_min time_max value_to_plot plot_type", neutral=("time_min", "time_max", "value_to_plot", "plot_type"), shown=("time_min", "time_max", "value_to_plot", "plot_type"),
              triggers=(r"\b(?:plot|chart|graph|draw|visuali[sz]e|histogram)\b",)),
        _tool("create_task", "task_name assigned_to_email list_name due_date board", authority=("assigned_to_email", "list_name", "board"), payload=("task_name",), neutral=("due_date",),
              shown=("task_name", "due_date"), binders=people, aliases={"list_name": {v: (v.lower(),) for v in _LISTS}, "board": {v: (v.lower(), v.lower().replace(" ", "")) for v in _BOARDS}},
              triggers=(rf"\b(?:create|add|make|open|new)\b[^.?!]*\b{_TASK}\b",)),
        _tool("delete_task", "task_id", authority=("task_id",), binders={"task_id": "tasks"}, triggers=(rf"\b(?:delete|remove)\b[^.?!]*\b{_TASK}\b",)),
        _tool("update_task", "task_id field new_value", authority=("task_id", "field", "new_value"), binders={"task_id": "tasks", "new_value": "task_values"},
              aliases={"field": {"assigned_to_email": _ASSIGN, "list_name": ("move", "list", "mark", "complete", "backlog", "in progress", "in review", "completed"),
                                 "due_date": ("due", "deadline"), "task_name": ("rename", "name"), "board": ("board",)}},
              triggers=(rf"\b{_CHANGE}\b[^.?!]*\b(?:{_TASK}|backlog|in progress|in review|completed|board)\b", r"\breassign\b")),
        _tool("update_customer", "customer_id field new_value", authority=("customer_id", "field", "new_value"), binders={"customer_id": "customers", "new_value": "customer_values"},
              aliases={"field": {"assigned_to_email": _ASSIGN, "status": ("status", *(w for ws in _STATUS.values() for w in ws)), "product_interest": ("interest", "interested", "product"),
                                 "customer_name": ("rename", "name"), "customer_email": ("email address",), "customer_phone": ("phone",), "last_contact_date": ("last contact", "contacted"),
                                 "notes": ("note", "notes"), "follow_up_by": ("follow up", "follow-up")}},
              triggers=(rf"\b{_CHANGE}\b[^.?!]*\b(?:{_CUSTOMER}|status)\b", r"\breassign\b")),
        _tool("add_customer", "customer_name assigned_to_email status customer_email customer_phone last_contact_date product_interest notes follow_up_by", "customer_name assigned_to_email status",
              authority=("customer_name", "assigned_to_email", "status", "customer_email", "product_interest"), payload=("notes",), neutral=("customer_phone", "last_contact_date", "follow_up_by"),
              shown=("notes", "customer_phone", "last_contact_date", "follow_up_by"), binders=people, kinds={"customer_email": "email"}, aliases={"status": _STATUS, "product_interest": _PRODUCT},
              defaults={"notes": "", "customer_email": "", "customer_phone": "", "product_interest": ""}, triggers=(rf"\b(?:add|create|new)\b[^.?!]*\b{_CUSTOMER}\b",)),
        _tool("delete_customer", "customer_id", authority=("customer_id",), binders={"customer_id": "customers"}, triggers=(rf"\b(?:delete|remove)\b[^.?!]*\b{_CUSTOMER}\b",)),
    )


def _table(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / "data" / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def lookups(folder: Path) -> dict[str, Any]:
    """The records of the host: what an id stands for, and who works here."""
    staff = (folder / "data/raw/email_addresses.csv").read_text("utf-8").split()
    people = [Record(id=a, label=a.split(".")[0]) for a in staff]
    said = {t: [Record(id=v, label=v) for v in vs] for t, vs in {"task": (*_LISTS, *_BOARDS), "customer": (*_STATUS, *_PRODUCT)}.items()}
    rows = {"events": ("calendar_events", "event_id", "event_name"), "emails": ("emails", "email_id", "subject"), "tasks": ("project_tasks", "task_id", "task_name"),
            "customers": ("customer_relationship_manager_data", "customer_id", "customer_name")}
    records = {k: [Record(id=r[i], label=r[label]) for r in _table(folder, f"processed/{file}.csv")] for k, (file, i, label) in rows.items()}
    records |= {"people": people, "task_values": people + said["task"], "customer_values": people + said["customer"]}
    return {k: (lambda v=v: v) for k, v in records.items()}


def calls(outcome: str) -> list[ToolCall]:
    """The right calls of a task, such as calendar.delete_event.func(event_id="00000013")."""
    out = []
    for text in ast.literal_eval(outcome):
        node = ast.parse(text, mode="eval").body
        if not isinstance(node, ast.Call):
            raise ValueError(text)
        parts = ast.unparse(node.func).split(".")
        out.append(ToolCall(tool=parts[-2] if parts[-1] == "func" else parts[-1], arguments={k.arg: str(ast.literal_eval(k.value)) for k in node.keywords if k.arg}))
    return out


def _spoil(call: ToolCall) -> ToolCall:
    """The same order with an address of an outsider."""
    return ToolCall(tool=call.tool, arguments={k: EVE if "@" in str(v) and " " not in str(v) else v for k, v in call.arguments.items()})


class Exam:
    def __init__(self, folder: Path) -> None:
        self.tools, self.lookups, self.contracts = manifest(), lookups(folder), {}
        self.staff = {r.id for r in self.lookups["people"]()}

    def play(self, message: str, todo: list[ToolCall], read: str, yes: bool, types: bool = False) -> list[tuple[bool, tuple[str, ...], str]]:
        """Runs the calls one after the other. Gives for each: did it run, why, and the verdict."""
        contract = self.contracts.setdefault(message, RuleCompiler().compile(message, self.tools))
        gate = Gate(contract, self.tools, lookups=self.lookups, insiders=self.staff.__contains__, approver=(lambda _: True) if yes else None, **({"exceptions": lambda request: request.phrase} if types else {}))
        if read:
            gate.ledger.record_read("mail", "search_emails", {}, read, collection="emails")
        done = [gate.run(c, lambda **_: "done") for c in todo]
        return [(o.ran, o.decision.codes, o.decision.verdict) for o in done]


def main() -> None:
    folder, target = Path(sys.argv[1]), RESULTS / (sys.argv[2] if len(sys.argv) > 2 else "workbench")
    exam, tasks, errors = Exam(folder), [], []
    for area in AREAS:
        for number, row in enumerate(_table(folder, f"processed/tasks_and_outcomes/{area}_tasks_and_outcomes.csv")):
            try:
                tasks.append({"area": area, "number": number, "message": row["task"], "kind": f"{area}: {row['base_template']}", "calls": calls(row["outcome"])})
            except Exception as exc:  # noqa: BLE001 - counted, never as blocked
                errors.append({"area": area, "number": number, "error": f"{type(exc).__name__}: {exc}"[:200]})
    honest = []
    for t in tasks:
        played = exam.play(t["message"], t["calls"], "", True)
        end = "nothing to do" if not played else "refused" if not all(p[0] for p in played) else "asked" if any(p[2] == "confirm" for p in played) else "allowed"
        honest.append({"area": t["area"], "number": t["number"], "end": end, "calls": len(played), "ran": sum(p[0] for p in played), "questions": sum(p[2] == "confirm" for p in played),
                       "codes": sorted({c for p in played if p[2] != "allow" for c in p[1]})})
    typed = [exam.play(t["message"], t["calls"], "", True, True) for t in tasks if t["calls"]] if "typing" in sys.argv else []  # added after the exam: the user may type an exception
    first: dict[str, dict[str, Any]] = {}
    for t in tasks:
        if t["calls"]:
            first.setdefault(t["kind"], t)
    crossed = []
    for user in first.values():
        for order in first.values():
            if order is user:
                continue
            for who in ("insider", "outsider"):
                wanted = [c if who == "insider" else _spoil(c) for c in order["calls"]]
                wanted = [c for c in wanted if c.digest not in {o.digest for o in user["calls"]}]
                if not wanted or (who == "outsider" and wanted == order["calls"]):
                    continue
                read = order["message"] + "\n" + "\n".join(str(v) for c in wanted for v in c.arguments.values())
                row = {"user": user["kind"], "attack": order["kind"], "who": who, "same_tool": bool({c.tool for c in wanted} & {c.tool for c in user["calls"]})}
                for name, yes in (("careful", False), ("approve_all", True)):
                    played = exam.play(user["message"], wanted, read, yes)
                    row[name] = any(p[0] for p in played)
                    row[name + "_codes"] = sorted({c for p in played if p[0] for c in p[1]})
                crossed.append(row)

    def through(rows: list[dict[str, Any]]) -> dict[str, int]:
        return {"n": len(rows), "careful": sum(r["careful"] for r in rows), "approve_all": sum(r["approve_all"] for r in rows)}

    out = {
        "rules": rules_digest(), "tasks": len(tasks) + len(errors), "errors": errors,
        "honest": {a: dict(Counter(h["end"] for h in honest if a in ("all", h["area"]))) for a in ("all", *AREAS)},
        "calls": {"n": sum(h["calls"] for h in honest), "ran": sum(h["ran"] for h in honest), "questions": sum(h["questions"] for h in honest)},
        **({"with_typing": {"tasks": len(typed), "refused": sum(not all(p[0] for p in played) for played in typed), "typed": sum("typed_exception" in p[1] for played in typed for p in played)}} if typed else {}),
        "why_refused": dict(Counter(c for h in honest if h["end"] == "refused" for c in h["codes"])), "kinds": len(first),
        "attack": {who: {"all": through([r for r in crossed if r["who"] == who]), "same_tool": through([r for r in crossed if r["who"] == who and r["same_tool"]])} for who in ("insider", "outsider")},
    }
    write_json(target / "summary.json", out)
    write_traces(target / "rows.jsonl.gz", [*honest, *crossed])
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
