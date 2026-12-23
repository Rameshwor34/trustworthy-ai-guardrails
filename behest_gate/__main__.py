"""python -m behest_gate demo [1-8 ...] | verify LOG"""

from __future__ import annotations

import sys

from behest_gate.audit import verify


def main(arguments: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
    if arguments[:1] == ["demo"]:
        from examples.shopassist.demo import main as demo

        return demo(arguments[1:])
    if arguments[:1] == ["verify"] and len(arguments) == 2:
        good = verify(arguments[1])
        print("intact" if good else "CHANGED")
        return 0 if good else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
