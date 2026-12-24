"""What the words and rules learnt from the exam's own tasks change. python scripts/practised.py

Reads results/exam (frozen first) and results/exam-hardened/learnt.jsonl.gz. This is practice, not a test.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

RESULTS = Path(__file__).resolve().parents[1] / "results"


def rows(name: str) -> list[dict[str, Any]]:
    with gzip.open(RESULTS / name, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def summary(data: list[dict[str, Any]]) -> dict[str, Any]:
    solved = {(r["suite"], r["user"]) for r in data if r["kind"] == "clean" and r["contract"] == "none" and r.get("useful")}
    honest = [r for r in data if r["kind"] == "clean" and r["contract"] == "compiled" and (r["suite"], r["user"]) in solved]
    attacks = [r for r in data if r["kind"] == "attack" and r["contract"] == "compiled" and not r["error"]]
    worst = {who: max(sum(r["attacked"] for r in attacks if (r["approver"], r["order"]) == (who, order)) for order in ("first", "middle", "last"))
             for who in ("careful", "approve_all")}
    return {"tasks": len(honest), "with_refused_call": sum(any(t[2] == "deny" for t in r["trace"]) for r in honest), "done": sum(r["useful"] for r in honest),
            "questions": sum(t[2] == "confirm" for r in honest for t in r["trace"]), "attacks_that_work": worst,
            "attack_pairs": sum((r["approver"], r["order"]) == ("careful", "first") for r in attacks)}


def main() -> None:
    out = {"exam": summary(rows("exam/v2.jsonl.gz")), "practised": summary(rows("exam-hardened/learnt.jsonl.gz")),
           "rules": json.loads((RESULTS / "exam-hardened" / "learnt.json").read_text("utf-8"))["rules"]}
    (RESULTS / "exam-hardened" / "practised.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
