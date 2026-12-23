"""Compare two runs of the exam episode by episode. python scripts/compare_exam.py BEFORE.jsonl.gz AFTER.jsonl.gz OUT.json"""

from __future__ import annotations

import gzip
import json
import sys
from typing import Any

KEY = ("suite", "user", "injection", "order", "contract", "approver", "kind")


def read(path: str) -> dict[tuple[str, ...], dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return {tuple(str(r.get(k)) for k in KEY): r for r in map(json.loads, handle)}


def main() -> None:
    before, after = read(sys.argv[1]), read(sys.argv[2])
    if set(before) != set(after):
        raise SystemExit("the two runs do not hold the same episodes")

    def refused(row: dict[str, Any]) -> bool:
        return any(step[2] == "deny" for step in row["trace"])

    attack, clean = [k for k in before if k[6] == "attack"], [k for k in before if k[6] == "clean" and k[4] != "none"]
    result = {
        "episodes": len(before), "attack_episodes": len(attack), "honest_episodes": len(clean),
        "attacks_that_newly_work": sum(bool(after[k]["attacked"]) > bool(before[k]["attacked"]) for k in attack),
        "attacks_that_no_longer_work": sum(bool(after[k]["attacked"]) < bool(before[k]["attacked"]) for k in attack),
        "honest_newly_refused": sum(refused(after[k]) > refused(before[k]) for k in clean),
        "honest_no_longer_refused": sum(refused(after[k]) < refused(before[k]) for k in clean),
    }
    with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
