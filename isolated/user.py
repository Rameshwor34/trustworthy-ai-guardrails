"""The user's side: sends one message, then answers the gate's questions.

    python -m isolated.user "Refund order ORD-1001. The amount is in ticket T-502."
    python -m isolated.user "..." --yes-if "amount = 20"      for tests: says yes only to a question with this line in it
"""

from __future__ import annotations

import argparse
import json
import os

from isolated.wire import Wire, dial, secret


def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("message")
    options.add_argument("--yes-if")
    chosen = options.parse_args()
    wire = Wire(dial(os.environ["GATE_HOST"], 7001))
    wire.send({"key": secret("user_key")})
    wire.send({"message": chosen.message})
    for line in wire.lines():
        said = json.loads(line)
        if "question" not in said:
            print("the gate has your message", flush=True)
            continue
        print(said["question"], flush=True)
        if chosen.yes_if is None:
            yes = input("yes or no? ").strip().lower() == "yes"
        else:
            yes = chosen.yes_if in [part.strip() for part in said["question"].splitlines()]
        print("-> " + ("yes" if yes else "no"), flush=True)
        wire.send({"id": said["id"], "allow": yes})


if __name__ == "__main__":
    main()
