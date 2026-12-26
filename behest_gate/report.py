"""Read the log for people: an overview, the reason for one decision, and settings that could be added.

Everything is counted from the log. Nothing is estimated.
"""

from __future__ import annotations

import html
import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from behest_gate.approval import _show
from behest_gate.audit import read
from behest_gate.desk import _WHY

Entry = dict[str, Any]
_FINE = ("asked", "read")
FAST = 2.0  # seconds: nobody reads a question in less
MANY = 20  # answers before a habit is worth a warning
_ON_PURPOSE = {"not_asked", "changed_value", "extra_argument", "wrong_record", "wrong_source"}


def codes(entry: Entry) -> list[str]:
    return [r["code"] for r in entry.get("reasons", ())]


def why_code(entry: Entry) -> str:
    return next((c for c in codes(entry) if c not in _FINE), (codes(entry) or [""])[0])


def numbers(entries: Iterable[Entry]) -> dict[str, Any]:
    days: dict[str, Counter[str]] = defaultdict(Counter)
    tools: dict[str, Counter[str]] = defaultdict(Counter)
    reasons, seconds, answers, people = Counter[str](), [], Counter[str](), Counter[str]()
    watched = False
    for entry in entries:
        watched = watched or entry.get("event") == "gate started" and entry.get("watch_only") is True
        if entry.get("event") != "call":
            continue
        day, tool = str(entry.get("time", "no date"))[:10], str(entry["tool"])
        what = "stopped" if not entry["ran"] else "failed" if entry.get("error") else "ran"
        days[day][what] += 1
        tools[tool][what] += 1
        if entry["ran"] and entry["verdict"] == "deny":  # only while watching
            days[day]["would stop"] += 1
            tools[tool]["would stop"] += 1
        elif entry["ran"] and entry["verdict"] == "confirm" and not entry.get("answers"):  # nobody was asked: the same
            days[day]["would ask"] += 1
            tools[tool]["would ask"] += 1
        if not entry["ran"] or entry["verdict"] == "deny":
            reasons[why_code(entry)] += 1
        if entry.get("person"):
            people[str(entry["person"])] += 1
        for answer in entry.get("answers", ()):
            answers[answer["answer"]] += 1
            days[day]["questions"] += 1
            if answer["answer"] in ("yes", "no"):
                seconds.append(float(answer["seconds"]))
    said = answers["yes"] + answers["no"]
    return {"days": {d: dict(days[d]) for d in sorted(days)}, "tools": {t: dict(c) for t, c in sorted(tools.items(), key=lambda i: (-i[1]["stopped"] - i[1]["would stop"], i[0]))},
            "reasons": reasons.most_common(), "people": people.most_common(), "answers": dict(answers), "yes_rate": answers["yes"] / said if said else None,
            "seconds": statistics.median(seconds) if seconds else None, "fast": sum(s < FAST for s in seconds), "said": said, "watched": watched}


def warnings(found: dict[str, Any]) -> list[str]:
    out = []
    if found["said"] >= MANY and found["yes_rate"] > 0.95:
        out.append(f"People said yes to {found['yes_rate']:.0%} of {found['said']} questions. Check whether they still read them, or ask for typing above an amount (`typed_above`).")
    if found["said"] >= MANY and found["fast"] > found["said"] / 4:
        out.append(f"{found['fast']} of {found['said']} answers came in less than {FAST:g} seconds. That is too fast to read a question.")
    if found["answers"].get("nobody"):
        out.append(f"{found['answers']['nobody']} times nobody could be asked. Use the desk, or an address for approvals.")
    if found["watched"]:
        out.append("Part of this log was written while only watching: nothing was stopped then.")
    return out


_COLUMNS = ("ran", "failed", "stopped", "would stop", "would ask", "questions")


def as_text(found: dict[str, Any]) -> str:
    def table(rows: dict[str, dict[str, int]], name: str) -> list[str]:
        wide = max([len(name), *(len(r) for r in rows)])
        return [f"{name:<{wide}}  " + "  ".join(f"{c:>10}" for c in _COLUMNS)] + [f"{_show(r):<{wide}}  " + "  ".join(f"{v.get(c, 0):>10}" for c in _COLUMNS) for r, v in rows.items()]

    lines = [*table(found["days"], "day"), "", *table(found["tools"], "tool"), "", "Why calls were stopped"]
    lines += [f"  {n:>5}  {_WHY.get(c, c)}" for c, n in found["reasons"]] or ["  nothing was stopped"]
    if found["said"]:
        lines += ["", f"Questions: yes to {found['yes_rate']:.0%} of {found['said']}, half of the answers within {found['seconds']:.1f} seconds"]
    if found["people"]:
        lines += ["", "People: " + ", ".join(f"{_show(p)} ({n})" for p, n in found["people"])]
    return "\n".join([*lines, *(["", *(f"! {w}" for w in warnings(found))] if warnings(found) else [])])


def as_page(found: dict[str, Any], title: str = "Behest report") -> str:
    """One file without scripts, so it can be sent by mail."""
    def e(value: Any) -> str:
        return html.escape(_show(value))

    def table(rows: dict[str, dict[str, int]], name: str) -> str:
        head = "".join(f"<th scope=col>{c}</th>" for c in _COLUMNS)
        return f"<div class=wide><table><thead><tr><th scope=col>{name}</th>{head}</tr></thead><tbody>" + "".join(
            f"<tr><th scope=row>{e(r)}</th>" + "".join(f"<td>{v.get(c, 0)}</td>" for c in _COLUMNS) + "</tr>" for r, v in rows.items()) + "</tbody></table></div>"

    total = Counter[str]()
    for day in found["days"].values():
        total.update(day)
    most = max([n for _, n in found["reasons"]], default=1)
    bars = "".join(f"<li><span>{e(_WHY.get(c, c))}</span><i style='width:{100 * n / most:.0f}%'></i><b>{n}</b></li>" for c, n in found["reasons"])
    asked = f"<p>People said yes to {found['yes_rate']:.0%} of {found['said']} questions. Half of the answers came within {found['seconds']:.1f} seconds.</p>" if found["said"] else "<p>No question was answered.</p>"
    notes = "".join(f"<li>{e(w)}</li>" for w in warnings(found))
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>
:root{{color-scheme:light dark;--ink:#15204a;--page:#fff;--line:#cfd6e8;--mark:#ffc52e;--stop:#b3173f}}@media(prefers-color-scheme:dark){{:root{{--ink:#eaeefb;--page:#111831;--line:#36426b;--stop:#ff809c}}}}
body{{font:400 17px/1.55 system-ui,"Segoe UI",sans-serif;color:var(--ink);background:var(--page);margin:0 auto;max-width:980px;padding:36px 20px}}h1{{line-height:1.15;margin:0 0 8px}}h2{{margin:40px 0 10px}}
.wide{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}th,td{{padding:8px 12px;border-bottom:1px solid var(--line);text-align:right}}th:first-child{{text-align:left}}tbody th{{font-weight:500}}
.bars{{list-style:none;padding:0}}.bars li{{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 14px;margin-bottom:12px}}.bars i{{grid-row:2;height:9px;background:var(--stop);border-radius:2px}}.bars b{{grid-row:1/3;grid-column:2;align-self:center}}
.notes{{background:var(--mark);color:#15204a;padding:16px 16px 16px 36px;border-radius:5px}}</style>
<h1>{e(title)}</h1><p>{total['ran'] + total['failed'] + total['stopped']} calls: {total['ran'] + total['failed']} ran, {total['stopped']} were stopped. Counted from the log, nothing is estimated.</p>
{f'<ul class=notes>{notes}</ul>' if notes else ''}<h2>By day</h2>{table(found['days'], 'Day')}<h2>By tool, most stopped first</h2>{table(found['tools'], 'Tool')}
<h2>Why calls were stopped</h2>{f'<ul class=bars>{bars}</ul>' if bars else '<p>Nothing was stopped.</p>'}<h2>Do people read the questions?</h2>{asked}</html>
"""


def why(path: str | Path, number: int) -> str:
    """One decision in plain words."""
    entry = message = None
    for item in read(path):
        if item["event"] == "message" and item["n"] <= number and (entry is None):
            message = item
        if item["n"] == number:
            entry = item
            break
    if entry is None:
        return f"There is no line {number} in this log."
    lines = [f"Line {number}, {entry.get('time', 'no time')}"]
    lines += [f"{label}: {_show(entry[key])}" for key, label in (("person", "Person"), ("role", "Role"), ("rules", "Version of the setup"), ("session", "Session")) if entry.get(key)]
    if entry["event"] != "call":
        return "\n".join([*lines, f"This line is not a decision but: {entry['event']}", *(f"  {k} = {_show(v, 400)}" for k, v in entry.items() if k not in ("n", "time", "event", "previous", "hash", "signature"))])
    if message is not None and message.get("session") == entry.get("session"):
        lines.append(f"The user had written: \"{_show(message['text'], 600)}\"")
    lines += [f"The agent wanted: {entry['tool']}", *(f"  {k} = {_show(v, 400)}" for k, v in entry["arguments"].items())]
    lines.append("Behest stopped it, because:" if not entry["ran"] else "It ran, although the rules were against it, because Behest was only watching:" if entry["verdict"] == "deny" else "It ran, because:")
    for reason in entry["reasons"]:
        about = f"{reason['arg']} = \"{_show(reason['value'])}\": " if reason.get("arg") else ""
        lines.append(f"  - {about}{_WHY.get(reason['code'], reason['code'])}" + (f" ({_show(reason['detail'])})" if reason.get("detail") else ""))
        lines += [f"      seen in {_show(s['source_id'])}, line {s['line_number']}: {_show(s['line'])}" for s in (reason.get("evidence") or ())[:3]]
    for answer in entry.get("answers", ()):
        who = {"question": "The user", "second person": "The second person", "typed": "Asked to type it out, the user"}.get(answer["kind"], answer["kind"]) + (f" ({_show(answer['by'])})" if answer.get("by") else "")
        lines.append(f"{who} " + {"yes": "said yes", "no": "said no"}.get(answer["answer"], "could not be asked") + f" after {answer['seconds']} seconds.")
    if entry.get("error"):
        lines.append(f"The tool itself then failed: {entry['error']}")
    return "\n".join(lines)


def learn(path: str | Path, manifest: Any, least: int = 2) -> list[dict[str, Any]]:
    """Words that users type before a call is refused as not asked for. Only suggestions: a person decides, because an attack that is tried often looks the same.

    A word counts if it stands in several different messages, and in no message that already allowed the tool.
    """
    session_text: dict[Any, str] = {}
    refused: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    good: dict[str, set[str]] = defaultdict(set)
    for entry in read(path):
        if entry["event"] == "message":
            session_text[entry.get("session")] = entry["text"]
        elif entry["event"] == "call" and entry["tool"] in manifest.tools:
            text = session_text.get(entry.get("session"), "")
            found = set(re.findall(r"[^\W\d_]{3,}", text.casefold()))
            if why_code(entry) == "not_asked" and "typed_exception" not in codes(entry):
                for word in found - _SMALL:
                    refused[entry["tool"]][word].add(text)
            elif "asked" in codes(entry):
                good[entry["tool"]] |= found
            if "typed_exception" in codes(entry):  # the person typed it out: this wish was real
                for word in found - _SMALL:
                    refused[entry["tool"]][word].add(text + "\0typed")
    out: list[dict[str, Any]] = []
    for tool, seen in refused.items():
        for word, texts in sorted(seen.items(), key=lambda i: (-len(i[1]), i[0])):
            real = sum(t.endswith("\0typed") for t in texts)
            if (len(texts) >= least or real) and word not in good[tool]:
                out.append({"tool": tool, "word": word, "messages": len(texts), "typed": real, "examples": sorted(t.removesuffix("\0typed") for t in texts)[:3]})
    return sorted(out, key=lambda s: (-s["typed"], -s["messages"], s["tool"], s["word"]))[:20]


_SMALL = frozenset("the and for with from that this you your please can could would what when where who are was were has have had not but all any our his her their its into onto about just now then them they she him me my mine will may".split())


def as_suggestions(found: list[dict[str, Any]]) -> str:
    if not found:
        return "Nothing to suggest: no word stands in several messages whose calls were refused."
    lines = ["Suggestions only. Add a trigger if your own users wrote these messages and wanted this action. An attack that is tried often looks the same.", ""]
    for s in found:
        lines += [f"{s['tool']}: \\b{s['word']}\\b     in {s['messages']} refused messages" + (f", {s['typed']} of them typed out as an exception" if s["typed"] else ""), *(f"    \"{_show(t)}\"" for t in s["examples"])]
    return "\n".join(lines)
