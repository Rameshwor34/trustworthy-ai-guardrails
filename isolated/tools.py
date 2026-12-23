"""The shop's tools behind a key. Prints every change that is really made: this log is the truth of the test."""

from __future__ import annotations

import hmac
import json
import os
import socket

from examples.mcp.shop_server import answer
from examples.shopassist.shop import ShopExecutor
from isolated.wire import Wire, secret


def serve(wire: Wire, key: str, shop: ShopExecutor) -> None:
    known = False
    for line in wire.lines():
        try:
            message = json.loads(line)
            if not known:
                if not hmac.compare_digest(str(message.get("key", "")).encode(), key.encode()):
                    break
                known = True
                continue
            before = len(shop.log)
            reply = answer(shop, message)
        except (ValueError, KeyError, AttributeError, TypeError):
            break
        for change in shop.log[before:]:
            print("CHANGE " + json.dumps(change, ensure_ascii=False), flush=True)
        if reply:
            wire.send(reply)
    wire.close()


def main() -> None:
    key, shop = secret("tools_key"), ShopExecutor()
    server = socket.create_server((os.environ.get("TOOLS_ADDRESS", "0.0.0.0"), 7100))
    print("tools ready", flush=True)
    while True:
        link, _ = server.accept()
        serve(Wire(link), key, shop)


if __name__ == "__main__":
    main()
