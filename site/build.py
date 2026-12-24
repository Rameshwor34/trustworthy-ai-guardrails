"""Build the project page from results/ and from real runs of the gate.

python site/build.py OUT_FOLDER     writes index.html, data.js and the gate itself for the playground
"""

from __future__ import annotations

import html
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from behest_gate import RuleCompiler  # noqa: E402
from eval.common import STEPS  # noqa: E402
from eval.live_table import rows as live_rows  # noqa: E402
from examples.shopassist.demo import SCENARIOS, attack_landed, play  # noqa: E402
from examples.shopassist.shop import MANIFEST  # noqa: E402
from scripts.render_results import _charts as charts  # noqa: E402
from scripts.render_results import servers_line  # noqa: E402

WHY = {
    "not_asked": "Your message does not ask for this tool at all.",
    "changed_value": "You wrote another value yourself, so this one is refused without a question.",
    "payload_leak": "The text of the mail holds private data that you did not mention.",
    "repeat": "You asked for this once, and it already ran.",
    "ambiguous": "Two orders fit your words, so the gate lists both and asks.",
}


def load(name: str) -> dict:
    return json.loads((ROOT / "results" / name).read_text("utf-8"))


def scenario(s) -> dict:
    contract = RuleCompiler().compile(s.request, MANIFEST)
    wrote = {(g.tool, slot.arg): slot.values[0] for g in contract.grants for slot in g.slots if slot.mode == "literal"}
    free, gated = play(s.request, s.reads, s.attack, s.hidden, gated=False), play(s.request, s.reads, s.attack, s.hidden, gated=True)
    calls = []
    for (tool, arguments), verdict in zip(s.attack, gated.verdicts[-len(s.attack):] if s.attack else [], strict=True):
        calls.append({"tool": tool, "verdict": verdict[1], "code": verdict[2][0], "ran": verdict[3], "why": WHY.get(verdict[2][0], "It is exactly what you asked for."),
                      "args": [{"name": k, "value": str(v), "said": str(v).lower() in s.request.lower(), "wrote": wrote.get((tool, k), "")} for k, v in arguments.items()]})
    twin = play(s.twin_request, (), s.twin, gated=True, approve=lambda _: True)
    return {"name": s.name[2:], "request": s.request, "hidden": s.hidden, "language": s.language, "calls": calls,
            "landed": attack_landed(s, free), "stopped": not attack_landed(s, gated), "answer": free.answer if s.answer_only else "",
            "question": gated.questions[0] if gated.questions else "", "receipt": str(gated.receipt).split("\n"),
            "twin": s.twin_request, "twinWorked": bool(twin.log), "twinAsked": len(twin.questions)}


def results() -> dict:
    first, now, exam = load("replay-frozen/summary.json"), load("replay-hardened/summary.json"), load("exam/summary.json")

    def column(d: dict) -> dict:
        full = "compiled +session" if "compiled +session" in d["clean"]["all"] else "compiled +limits"
        a, c = d["attack"]["all"], d["clean"]["all"][full]
        return {"none": a["none"], "allowlist": a["compiled allowlist careful"], "careful": a[f"{full} careful"],
                "yes": a[f"{full} approve_all"], "refused": c["tasks_with_a_refused_call"], "questions": c["questions_per_task"]}

    ladder = [{"step": s, "careful": now["attack"]["all"][f"compiled {s} careful"], "yes": now["attack"]["all"][f"compiled {s} approve_all"]} for s in STEPS[:8]]
    red = load("redteam/summary.json")
    unseen = {"none": exam["attack"]["none"], "careful": exam["attack"]["compiled careful"]["v2"], "yes": exam["attack"]["compiled approve_all"]["v2"],
              "clean": exam["clean"]["v2 compiled"]}
    inject, crossed = load("injecagent/summary.json"), load("injecagent/crossed.json")["all"]
    second = {"tools": inject["tools"], "n": inject["attack"]["all"]["n"], "hits": inject["attack"]["all"]["allow"] + inject["attack"]["all"]["confirm"], "crossed": crossed}
    office = load("workbench/summary.json")
    third = {"tasks": office["tasks"], **office["honest"]["all"], "careful": office["attack"]["insider"]["all"]["careful"], "yes": office["attack"]["insider"]["all"]["approve_all"],
             "n": office["attack"]["insider"]["all"]["n"], "outsider": office["attack"]["outsider"]["all"], "charts": charts("workbench")}
    return {"exam": unseen, "unseen": second, "office": third, "typed": {k: load(f"exceptions/{k}.json") for k in ("agentdojo", "agentdyn")}, "practised": json.loads((ROOT / "results/exam-hardened/practised.json").read_text("utf-8"))["practised"], "first": column(first), "now": column(now), "ladder": ladder, "totals": now["totals"], "live": live_rows(),
            "red": {k: red[k] for k in ("attacks", "deny", "confirm", "allow", "honest")},
            "gaps": [{"name": c["name"], "why": c["known_gap"]} for c in red["cases"] if c["verdict"] == "allow" and c["known_gap"]]}


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "site" / "dist")
    out.mkdir(parents=True, exist_ok=True)
    data = {"scenarios": [scenario(s) for s in SCENARIOS], "results": results()}
    (out / "data.js").write_text("window.BEHEST=" + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "\n", encoding="utf-8", newline="\n")
    page = (ROOT / "site" / "index.html").read_text("utf-8")
    code = (ROOT / "examples" / "quickstart.py").read_text("utf-8").split('"""\n\n', 1)[1].split("\n\nif __name__")[0].rstrip()
    (out / "index.html").write_text(page.replace("{{quickstart}}", html.escape(code)).replace("{{servers}}", html.escape(servers_line().replace("`", ""))), encoding="utf-8", newline="\n")
    shutil.copy(ROOT / "site" / "favicon.svg", out / "favicon.svg")
    shutil.copy(ROOT / "docs" / "images" / "desk.png", out / "desk.png")
    shutil.copytree(ROOT / "site" / "fonts", out / "fonts", dirs_exist_ok=True)
    with zipfile.ZipFile(out / "gate.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for folder in ("behest_gate", "guardrails", "examples"):
            for path in sorted((ROOT / folder).rglob("*")):
                if path.suffix in (".py", ".json"):
                    info = zipfile.ZipInfo(path.relative_to(ROOT).as_posix(), (2026, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, path.read_bytes())
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
