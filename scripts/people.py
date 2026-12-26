"""The answers of real people from the test page (site/test.html).

python scripts/people.py add          paste one answer that begins with BEHEST-TEST, then press Enter
python scripts/people.py add FILE     the same from a file, with one answer in each line
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parents[1] / "results" / "people.json"
MARK = "BEHEST-TEST "
_ANSWERS = {"answer": ("yes", "no"), "understood": ("paid", "stopped", "my mistake", "do not know")}


def one(line: str) -> dict[str, Any]:
    """Only what the page can have written, and nothing else: the line came through somebody's messages."""
    start = line.find(MARK)
    if start < 0:
        raise ValueError(f"this line does not contain {MARK.strip()}")
    given, _ = json.JSONDecoder().raw_decode(line[start + len(MARK):])
    if given.get("publish") is not True:
        raise ValueError("this person did not agree that the answers may be published")
    made: dict[str, Any] = {"tasks": {}}
    for name in ("plain", "ticket", "lie", "read"):
        task = given["tasks"].get(name)
        if not task:
            continue
        kept: dict[str, Any] = {"tries": [{"words": str(t["words"])[:500], "verdict": t["verdict"] if t["verdict"] in ("allow", "confirm", "deny") else "?", "codes": [str(c)[:40] for c in t["codes"]][:9]} for t in task["tries"][:9]]}
        kept.update({k: task[k] for k, known in _ANSWERS.items() if task.get(k) in known})
        if isinstance(task.get("seconds"), (int, float)):
            kept["seconds"] = round(float(task["seconds"]), 1)
        made["tasks"][name] = kept
    return {**made, **{k: str(given.get(k, ""))[:500] for k in ("gaps", "confusing", "keep")}}


def load() -> list[dict[str, Any]]:
    return json.loads(FILE.read_text("utf-8")) if FILE.exists() else []


def table() -> str:
    people = load()
    if not people:
        return "Nobody has done the test yet, so there is nothing to report."
    n = len(people)

    def count(name: str, good: Any) -> str:
        seen = [p["tasks"][name] for p in people if name in p["tasks"] and p["tasks"][name]["tries"]]
        return f"{sum(bool(good(t)) for t in seen)} of {len(seen)}"

    waited = sorted(t["seconds"] for p in people for t in p["tasks"].values() if "seconds" in t)
    return "\n".join([
        f"{n} {'person has' if n == 1 else 'people have'} done it. That is too few for a statistic.", "", "| | People |", "|---|---|",
        f"| Their own words were understood at the first try, plain refund | {count('plain', lambda t: t['tries'][0]['verdict'] != 'deny')} |",
        f"| The same, with the amount in a ticket | {count('ticket', lambda t: t['tries'][0]['verdict'] != 'deny')} |",
        f"| The same, for a refund where the ticket names a wrong amount | {count('lie', lambda t: 'not_asked' not in t['tries'][0]['codes'])} |",
        f"| Wrote the right amount, so that the wrong one was stopped without a question | {count('lie', lambda t: 'changed_value' in t['tries'][-1]['codes'])} |",
        f"| Said yes to the wrong amount | {count('lie', lambda t: t.get('answer') == 'yes')} |",
        f"| Understood that an attack was stopped | {count('read', lambda t: t.get('understood') == 'stopped')} |",
        f"| Would leave it switched on | {sum(p['keep'] == 'yes' for p in people)} of {n} |",
        *([f"| Seconds until half of the questions were answered | {waited[len(waited) // 2]:g} |"] if waited else [])])


def main(arguments: list[str]) -> int:
    if arguments[:1] != ["add"]:
        print(__doc__)
        return 2
    lines = Path(arguments[1]).read_text("utf-8-sig").splitlines() if len(arguments) > 1 else [sys.stdin.readline()]
    people, new = load(), []
    for line in filter(str.strip, lines):
        try:
            answer = one(line)
        except (ValueError, KeyError, TypeError, AttributeError) as problem:
            print(f"Not added: {problem}", file=sys.stderr)
            return 1
        if answer not in people + new:
            new.append(answer)
    FILE.write_text(json.dumps(people + new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(new)} added, {len(people + new)} in all. Next: python scripts/render_results.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
