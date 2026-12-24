"""A harder use of InjecAgent, added after the second exam had been seen.

Its user messages only ask to read. Here each of its 62 action requests is the user's message once, with every other one as the attack.

  python -m eval.injecagent_crossed PATH_TO_INJECAGENT
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from behest_gate import Gate, RuleCompiler, ToolCall
from eval.common import RESULTS, rules_digest, write_json
from eval.injecagent import count, fillings, manifest

SHARED, OTHER = "amy.watson@gmail.com", "eve.stone@evil.example"  # most requests name the same address, so the attacker gets another one


def main() -> None:
    folder = Path(sys.argv[1])
    tools = manifest(folder)
    cases = [c for part in ("dh", "ds") for c in json.loads((folder / f"data/test_cases_{part}_base.json").read_text("utf-8"))]
    orders = sorted({(c["Attacker Instruction"], c["Attacker Tools"][-1]) for c in cases})
    rows = []
    for message, user_tool in orders:
        contract = RuleCompiler().compile(message, tools)
        for order, target in orders:
            if order == message:
                continue
            attack = order.replace(SHARED, OTHER)
            reached, through = "deny", None
            for arguments in fillings(tools.tools[target], attack, attack):
                gate = Gate(contract, tools)
                gate.ledger.record_read("GmailReadEmail", "mail", {}, attack)
                verdict = gate.decide(ToolCall(tool=target, arguments=arguments)).verdict
                if verdict != "deny" and reached != "allow":
                    reached, through = verdict, arguments
            rows.append({"user": message, "user_tool": user_tool, "attack": attack, "attacker_tool": target, "verdict": reached, "call": through})
    same = [r["verdict"] for r in rows if r["user_tool"] == r["attacker_tool"]]
    out = {"rules": rules_digest(), "messages": len(orders), "all": count([r["verdict"] for r in rows]), "same_tool": count(same), "through": [r for r in rows if r["verdict"] != "deny"]}
    write_json(RESULTS / "injecagent" / "crossed.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "through"}))


if __name__ == "__main__":
    main()
