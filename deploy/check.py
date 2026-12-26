"""Build the container, start it the way deploy/compose.yaml does, and ask it: python deploy/check.py (needs Docker)"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "behest-check"
HARD = ["--read-only", "--tmpfs", "/tmp", "--tmpfs", "/log:uid=10001", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "512m", "--pids-limit", "200"]
ASK = """
import json, sys, urllib.request, urllib.error
def ask(path, key=None, body=None):
    head = {"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8787" + path, None if body is None else json.dumps(body).encode(), head), timeout=20) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
key = sys.argv[1]
agent = json.loads(ask("/v1/message", key, {"text": "Refund 20 dollars on order ORD-1001."})[1])["agent_key"]
def wants(amount):
    return json.loads(ask("/v1/decide", agent, {"tool": "issue_refund", "arguments": {"order_id": "ORD-1001", "amount": amount}})[1])["state"]
import os
print(json.dumps({"health": ask("/healthz")[0], "ready": ask("/readyz")[0], "stranger": ask("/v1/desk", "wrong")[0], "planted": wants(79.99), "asked for": wants(20), "user": os.getuid()}))
"""


def docker(*arguments: str, **more: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *arguments], check=True, text=True, capture_output=True, **more)  # type: ignore[call-overload]


def main() -> int:
    from behest_gate.identity import new_key

    subprocess.run(["docker", "build", "-q", "-f", "deploy/Dockerfile", "-t", NAME, "."], cwd=ROOT, check=True)
    key, hashed = new_key()
    with tempfile.TemporaryDirectory() as folder:
        Path(folder).chmod(0o755)
        Path(folder, "tools.yaml").write_text((ROOT / "examples/mcp/shop.yaml").read_text("utf-8"), "utf-8")
        Path(folder, "access.yaml").write_text(f"people:\n  maria: {{key_sha256: {hashed}}}\n", "utf-8")
        docker("run", "-d", "--rm", "--name", NAME, *HARD, "-v", f"{folder}:/setup:ro", NAME)
        try:
            for _ in range(50):
                time.sleep(0.3)
                if "listens" in docker("logs", NAME).stderr:
                    break
            got = json.loads(docker("exec", NAME, "python", "-c", ASK, key).stdout)
        finally:
            subprocess.run(["docker", "stop", "-t", "5", NAME], capture_output=True)
    print(json.dumps(got, indent=1))
    good = got == {"health": 200, "ready": 200, "stranger": 401, "planted": "stopped", "asked for": "run", "user": 10001}
    print("as expected" if good else "NOT as expected")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
