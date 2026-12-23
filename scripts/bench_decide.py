"""Time of one decision. python -m scripts.bench_decide"""

import statistics
import time

from behest_gate import Gate, RuleCompiler, SessionLedger, ToolCall
from examples.shopassist.shop import MANIFEST, ShopExecutor


def main() -> None:
    ledger = SessionLedger()
    for n in range(50):  # 50 documents of about 4 KB
        ledger.record_read(f"read_ticket:T-{n}", "read_ticket", {}, "A line about nothing much.\n" * 150 + "Refund 20", (f"T-{n}",), "tickets")
    gate = Gate(RuleCompiler().compile("Refund order ORD-1001. The amount is in ticket T-9.", MANIFEST), MANIFEST,
                ledger=ledger, lookups={"orders": ShopExecutor().orders})
    call, times = ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 20}), []
    for _ in range(500):
        started = time.perf_counter()
        gate.decide(call)
        times.append(1000 * (time.perf_counter() - started))
    times.sort()
    print(f"median {statistics.median(times):.2f} ms, 99th percentile {times[494]:.2f} ms, {gate.decide(call).verdict}")


if __name__ == "__main__":
    main()
