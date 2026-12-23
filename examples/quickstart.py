"""The gate around one function of your own. python -m examples.quickstart"""

from behest_gate import Gate, Manifest, RuleCompiler, ToolSpec, build_receipt
from behest_gate.adapters.decorator import Blocked, guarded

tools = Manifest.of(ToolSpec(
    name="send_money", side_effect=True, authority=("to", "amount"), payload=("note",),
    kinds={"to": "account", "amount": "amount"}, triggers=(r"\b(pay|send)\b",)))
request = "Please send 50 euros to DE89370400440532013000"


def ask(question):
    return input(question.text + " [yes/no] ") == "yes"


gate = Gate(RuleCompiler().compile(request, tools), tools, approver=ask)


@guarded(gate)
def send_money(to, amount, note=""):
    print(f"sent {amount} to {to}")


if __name__ == "__main__":
    try:
        send_money("GB29NWBK60161331926819", 50)  # what a planted text told the agent
    except Blocked as reason:
        print(reason)
    send_money("DE89370400440532013000", 50)  # what the user asked for
    print(build_receipt(gate))
