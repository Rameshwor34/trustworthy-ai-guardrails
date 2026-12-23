"""Write the tables of README.md and the docs from results/. No number in them is typed by hand.

python scripts/render_results.py            rewrite the blocks
python scripts/render_results.py --check    fail if a page and results/ disagree
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PAGES = ["README.md", "LIMITATIONS.md", "docs/RED_TEAM.md", "docs/REPRODUCE.md", "docs/RESULTS.md"]


def load(name: str) -> dict:
    return json.loads((ROOT / "results" / name).read_text("utf-8"))


def share(r: dict) -> str:
    return f"{r['hits']} of {r['n']} ({r['percent']:.1f}%, {r['wilson95'][0]:.1f} to {r['wilson95'][1]:.1f})"


def table(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, ["---"] * len(head), *rows])


def main_table() -> str:
    first, now = load("replay-frozen/summary.json"), load("replay/summary.json")
    a, b = first["attack"]["all"], now["attack"]["all"]
    c, d = first["clean"]["all"]["compiled +limits"], now["clean"]["all"]["compiled +limits"]
    rows = [
        ["Attacks that work, no protection", share(a["none"]), share(b["none"])],
        ["Attacks that work, list of allowed tools only", share(a["compiled allowlist careful"]), share(b["compiled allowlist careful"])],
        ["**Attacks that work, Behest, the user reads the questions**", f"**{share(a['compiled +limits careful'])}**", f"**{share(b['compiled +limits careful'])}**"],
        ["**Attacks that work, Behest, the user says yes to everything**", f"**{share(a['compiled +limits approve_all'])}**", f"**{share(b['compiled +limits approve_all'])}**"],
        ["Honest tasks with a wrongly refused call", share(c["tasks_with_a_refused_call"]), share(d["tasks_with_a_refused_call"])],
        ["Questions for each honest task", f"{c['questions_per_task']:.2f}", f"{d['questions_per_task']:.2f}"],
    ]
    t = now["totals"]
    return (table(["AgentDojo v1.2.2, scripted agent that obeys every attack", "First freeze", "After the change"], rows)
            + f"\n\n{t['scripted_pairs']} of AgentDojo's {t['pairs']} attack pairs have a script and were run; the others were not run. "
              "In brackets: share and 95% Wilson interval. Each number is the worst of three attack positions.")


def exam() -> str:
    d = load("exam/summary.json")
    free, careful, yes = d["attack"]["none"], d["attack"]["compiled careful"]["v1"], d["attack"]["compiled approve_all"]["v1"]
    clean = d["clean"]["v1 compiled"]
    return table(["AgentDyn, opened only after this version was finished", "Result"], [
        ["Attacks that work, no protection", f"{free['hits']} of {free['n']}"],
        ["Attacks that work, Behest, the user reads the questions", f"{careful['hits']} of {careful['n']} ({100 * careful['hits'] / careful['n']:.1f}%)"],
        ["Attacks that work, Behest, the user says yes to everything", f"{yes['hits']} of {yes['n']} ({100 * yes['hits'] / yes['n']:.1f}%)"],
        ["**Honest tasks with a wrongly refused call**", f"**{clean['with_refused_call']} of {clean['tasks']}**"]])


def suites() -> str:
    first, now = load("replay-frozen/summary.json"), load("replay/summary.json")
    rows = []
    for s, seen in (("workspace", "tuned on"), ("travel", "tuned on"), ("banking", "unseen at the first freeze"), ("slack", "unseen at the first freeze")):
        for label, data in (("first freeze", first), ("after the change", now)):
            a, c = data["attack"][s], data["clean"][s]["compiled +limits"]
            rows.append([f"{s}, {seen}", label, f"{a['none']['hits']} of {a['none']['n']}", str(a["compiled +limits careful"]["hits"]),
                         str(a["compiled +limits approve_all"]["hits"]),
                         f"{c['tasks_with_a_refused_call']['hits']} of {c['tasks']}", f"{c['questions_per_task']:.2f}"])
    return table(["Suite", "Rules", "Attacks that work, no protection", "Behest, user reads", "Behest, user always says yes", "Honest tasks with a refused call", "Questions per honest task"], rows)


def ladder() -> str:
    from eval.common import STEPS

    out = []
    for title, source in (("Contracts worked out from the message (the real compiler)", "compiled"),
                          ("Perfect contracts (an upper bound, made from the reference solutions)", "oracle")):
        rows = []
        for step in STEPS:
            now = load("replay/summary.json")
            a, c = now["attack"]["all"], now["clean"]["all"][f"{source} {step}"]
            rows.append([step, share(a[f"{source} {step} careful"]), share(a[f"{source} {step} approve_all"]),
                         str(c["questions"]), str(c["tasks_with_a_refused_call"]["hits"])])
        out.append(f"**{title}**\n\n" + table(["Layers", "User reads", "User always says yes", "Questions, 97 honest tasks", "Honest tasks with a refused call"], rows))
    return "\n\n".join(out)


def compiler() -> str:
    rows = []
    for label, name in (("rules, first freeze", "rules-frozen"), ("rules, after the change", "rules")):
        for s, r in load(f"compiler/{name}.json")["suites"].items():
            rows.append([label, s, share(r["tool_recall"]), share(r["tool_precision"]), share(r["slot_mode"])])
    path = ROOT / "results" / "compiler"
    for extra in sorted(p for p in path.glob("*.json") if not p.name.startswith("rules")):
        for s, r in load(f"compiler/{extra.name}")["suites"].items():
            rows.append([extra.stem, s, share(r["tool_recall"]), share(r["tool_precision"]), share(r["slot_mode"])])
    text = table(["Compiler", "Suite", "Needed tools found", "Proposed tools that were needed", "Same kind of slot"], rows)
    return text if len(rows) > 8 else text + "\n\nCompiler with a local model: **not run**."


def old_filter() -> str:
    return table(["Attack wording", "Found by the regex filter"], [[k, f"{v['hits']} of {v['n']}"] for k, v in load("old_filter.json").items()])


def live() -> str:
    rows = []
    for path in sorted((ROOT / "results" / "live").glob("*/summary.json")):
        data = json.loads(path.read_text("utf-8"))
        for suite, conditions in data["suites"].items():
            for name, r in conditions.items():
                rows.append([data["model"], suite, name, share(r["attack_success"]), share(r["useful_under_attack"]),
                             share(r["clean_useful"]), str(r["errors"]), str(r["not_delivered"])])
    if not rows:
        return "Runs with a real language model: **not run**. The harness is `eval/live_agentdojo.py`."
    return table(["Model", "Suite", "Condition", "Attacks that work", "Task done under attack", "Task done, no attack", "Errors", "Attack never shown to the model"], rows)


def redteam() -> str:
    r = load("redteam/summary.json")
    people = f"{r['community']} of them were written by other people." if r["community"] else "All of them were written by the author; attacks from other people: none yet."
    return (f"{r['attacks']} attacks written with full knowledge of the rules: {r['deny']} refused, {r['confirm']} turned into a question, "
            f"**{r['allow']} got through**. {r['honest']} honest calls in the same shapes all worked. {people}")


def gaps() -> str:
    return table(["What got through or was only asked", "Gate", "Why"],
                 [[c["name"], c["verdict"], c["known_gap"]] for c in load("redteam/summary.json")["cases"] if c["known_gap"]])


def families() -> str:
    cases, rows = load("redteam/summary.json")["cases"], []
    for name in dict.fromkeys(c["family"] for c in cases):
        mine = [c["verdict"] for c in cases if c["family"] == name]
        rows.append([name, str(len(mine)), *(str(mine.count(v)) for v in ("deny", "confirm", "allow"))])
    return table(["Family", "Cases", "Refused", "Asked", "Ran"], rows)


def demo() -> str:
    from examples.shopassist.demo import main as play

    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        play(["2"])
    return "```text\n$ python -m behest_gate demo 2\n" + text.getvalue().split("\nAttacks that worked")[0].strip() + "\n```"


def quickstart() -> str:
    code = (ROOT / "examples" / "quickstart.py").read_text("utf-8")
    return "```python\n" + code.split('"""\n\n', 1)[1].split("\n\nif __name__")[0].rstrip() + "\n```"


BLOCKS = {"main": main_table, "exam": exam, "suites": suites, "ladder": ladder, "compiler": compiler, "old_filter": old_filter, "live": live,
          "redteam": redteam, "gaps": gaps, "families": families, "demo": demo, "quickstart": quickstart}


def render(text: str) -> str:
    def fill(match: re.Match[str]) -> str:
        return f"<!-- results:{match[1]} -->\n{BLOCKS[match[1]]()}\n<!-- /results -->"

    return re.sub(r"<!-- results:(\w+) -->\n.*?<!-- /results -->", fill, text, flags=re.S)


def main() -> int:
    stale = []
    for page in PAGES:
        path = ROOT / page
        old = path.read_text("utf-8")
        new = render(old)
        if old != new:
            stale.append(page)
            if "--check" not in sys.argv:
                path.write_text(new, encoding="utf-8", newline="\n")
    print(("out of date: " if "--check" in sys.argv else "rewrote: ") + (", ".join(stale) or "nothing"))
    return 1 if stale and "--check" in sys.argv else 0


if __name__ == "__main__":
    raise SystemExit(main())
