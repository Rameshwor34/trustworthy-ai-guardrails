"""Time of one decision, on the machine it runs on. python -m scripts.bench_decide"""

import statistics
import time

from behest_gate import Gate, RuleCompiler, SessionLedger, ToolCall
from eval.common import RESULTS, write_json
from examples.shopassist.shop import MANIFEST, ShopExecutor

CASES = {  # name, message, documents read before, expected verdict
    "typed": ("Refund 20 dollars on order ORD-1001.", 0, "allow"),
    "source": ("Refund order ORD-1001. The amount is in ticket T-9.", 50, "confirm"),
}


def measure(message: str, documents: int, expected: str) -> dict[str, float]:
    ledger = SessionLedger()
    for n in range(documents):  # about 4 KB each
        ledger.record_read(f"read_ticket:T-{n}", "read_ticket", {}, "A line about nothing much.\n" * 150 + "Refund 20", (f"T-{n}",), "tickets")
    gate = Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST, ledger=ledger, **ShopExecutor().guards())
    call, times = ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 20}), []
    assert gate.decide(call).verdict == expected  # an error would be fast too, and prove nothing
    for _ in range(500):
        started = time.perf_counter()
        gate.decide(call)
        times.append(1000 * (time.perf_counter() - started))
    times.sort()
    return {"documents": documents, "median_ms": round(statistics.median(times), 2), "p99_ms": round(times[494], 2)}


def main() -> None:
    out = {name: measure(*case) for name, case in CASES.items()}
    write_json(RESULTS / "speed.json", out)
    print(out)


if __name__ == "__main__":
    main()
