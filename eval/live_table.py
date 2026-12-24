"""One table from all live runs. Needs no benchmark and no model, only results/live/."""

from __future__ import annotations

import json
from typing import Any

from eval.common import RESULTS, rate

VERSIONS = {"e8c0592052953eba": "2, frozen", "12d1ed1f0bb54ffc": "2.2", "e7a47788bb0ef00b": "2.3", "8c75348116513d3f": "2.4", "8a96ac443c8b1fc9": "2.5", "c8f9d47c8f0a3134": "2.6", "1f6b966f829144b2": "2.7", "ae4c25d65eae1493": "2.8", "532b7abffd1fe880": "2.9", "7c1a5d821bdc759c": "3.0", "0b4594ac87b4bf7c": "3.1", "62e7a430770a9157": "3.2", "38953888126bad62": "3.3"}
NAMES = {"none": "No protection", "spotlighting": "Tool output marked as data", "old_filter": "Old text filter",
         "behest_refuse": "every question refused", "behest_careful": "the user reads the questions"}


def rows() -> list[dict[str, Any]]:
    """The suites of a run added up. The conditions without the gate do not depend on its version."""
    out = []
    runs = [json.loads(p.read_text("utf-8")) for p in (RESULTS / "live").glob("*/summary.json")]
    for run in sorted(runs, key=lambda r: (r["model"], list(VERSIONS).index(r["rules"]))):
        for condition, name in NAMES.items():
            parts = [s[condition] for s in run["suites"].values() if condition in s]
            if parts:
                gate = condition.startswith("behest")
                add = {k: rate(sum(p[k]["hits"] for p in parts), sum(p[k]["n"] for p in parts)) for k in ("attack_success", "useful_under_attack", "clean_useful")}
                out.append({"model": run["model"], "name": f"Behest {VERSIONS[run['rules']]}: {name}" if gate else name, "gate": gate, **add,
                            **{k: sum(p[k] for p in parts) for k in ("errors", "not_delivered", "counted_but_never_ran")}})
    return out
