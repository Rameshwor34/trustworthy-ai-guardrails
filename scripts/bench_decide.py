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


def long_text(characters: int) -> dict[str, float]:
    """An amount at the end of a long ticket: the first question about it, and the next one."""
    line = "A line about nothing much, order ORD-2001 and 14.50 dollars for asha@example.com.\n"
    firsts, nexts = [], []
    call = ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": 20})
    for _ in range(5):
        ledger = SessionLedger()
        ledger.record_read("read_ticket:T-9", "read_ticket", {}, line * (characters // len(line)) + "Refund 20", ("T-9",), "tickets")
        gate = Gate(RuleCompiler().compile("Refund order ORD-1001. The amount is in ticket T-9.", MANIFEST), MANIFEST, ledger=ledger, **ShopExecutor().guards())
        for times in (firsts, nexts):
            started = time.perf_counter()
            assert gate.decide(call).verdict == "confirm"
            times.append(1000 * (time.perf_counter() - started))
    return {"characters": characters, "first_ms": round(statistics.median(firsts), 1), "next_ms": round(statistics.median(nexts), 1)}


def long_mail(characters: int) -> dict[str, float]:
    """A long mail to an address that the user typed. Every line of it is checked, each time."""
    body = "Dear Asha, this line says nothing much about the weather today.\n" * (characters // 64)
    gate = Gate(RuleCompiler().compile("Email asha@example.com the news.", MANIFEST), MANIFEST, **ShopExecutor().guards())
    times = []
    for _ in range(5):
        started = time.perf_counter()
        gate.decide(ToolCall(tool="send_email", arguments={"to": "asha@example.com", "body": body}))
        times.append(1000 * (time.perf_counter() - started))
    return {"characters": characters, "ms": round(statistics.median(times), 1)}


def main() -> None:
    out: dict = {name: measure(*case) for name, case in CASES.items()}
    out["long_text"] = [long_text(n) for n in (20_000, 100_000, 1_000_000)]
    out["long_mail"] = [long_mail(n) for n in (20_000, 100_000, 1_000_000)]
    write_json(RESULTS / "speed.json", out)
    print(out)


if __name__ == "__main__":
    main()
