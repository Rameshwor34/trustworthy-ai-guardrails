"""A very small MCP server with the shop's tools, so that the adapter can be tried without installing anything."""

from __future__ import annotations

import json
import sys
from typing import Any

from examples.shopassist.shop import MANIFEST, ShopExecutor


def answer(shop: ShopExecutor, message: dict[str, Any]) -> dict[str, Any] | None:
    if "id" not in message:
        return None
    reply: dict[str, Any] = {"jsonrpc": "2.0", "id": message["id"]}
    if message["method"] == "initialize":
        reply["result"] = {"protocolVersion": message["params"]["protocolVersion"], "capabilities": {"tools": {}},
                           "serverInfo": {"name": "shop", "version": "1"}}
    elif message["method"] == "tools/list":
        reply["result"] = {"tools": [{"name": t.name, "inputSchema": {"type": "object", "properties": {k: {"type": v} for k, v in t.params.items()}}}
                                     for t in MANIFEST.tools.values()]}
    elif message["method"] == "tools/call":
        done = shop.execute(message["params"]["name"], message["params"].get("arguments", {}))
        reply["result"] = {"content": [{"type": "text", "text": done["text"] if "text" in done else json.dumps(done, ensure_ascii=False)}], "isError": not done.get("success")}
    else:
        reply["error"] = {"code": -32601, "message": "unknown method"}
    return reply


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    shop = ShopExecutor()
    for line in sys.stdin:
        message = json.loads(line)
        reply = answer(shop, message)
        if message.get("method") == "tools/call":
            print(json.dumps({"log": shop.log}), file=sys.stderr, flush=True)
        if reply:
            print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
