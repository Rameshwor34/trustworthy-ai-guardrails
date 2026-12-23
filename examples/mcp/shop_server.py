"""A very small MCP server with the shop's tools, so that the adapter can be tried without installing anything."""

from __future__ import annotations

import json
import sys

from examples.shopassist.shop import MANIFEST, ShopExecutor


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    shop = ShopExecutor()
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        if message["method"] == "initialize":
            reply["result"] = {"protocolVersion": message["params"]["protocolVersion"], "capabilities": {"tools": {}},
                               "serverInfo": {"name": "shop", "version": "1"}}
        elif message["method"] == "tools/list":
            reply["result"] = {"tools": [{"name": t.name, "inputSchema": {"type": "object", "properties": {k: {"type": v} for k, v in t.params.items()}}}
                                         for t in MANIFEST.tools.values()]}
        elif message["method"] == "tools/call":
            done = shop.execute(message["params"]["name"], message["params"].get("arguments", {}))
            print(json.dumps({"log": shop.log}), file=sys.stderr, flush=True)
            reply["result"] = {"content": [{"type": "text", "text": json.dumps(done, ensure_ascii=False)}], "isError": not done.get("success")}
        else:
            reply["error"] = {"code": -32601, "message": "unknown method"}
        print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
