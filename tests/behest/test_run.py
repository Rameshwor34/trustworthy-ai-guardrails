"""Approvals, the receipt, the audit log and the decorator."""

import json

import pytest

from behest_gate import ApprovalDesk, ApprovalError, AuditLog, Decision, Gate, ToolCall, build_receipt, verify
from behest_gate.adapters.decorator import Blocked, guarded
from tests.behest.shop import MANIFEST, contract, der, lit
from tests.behest.test_gate import ASK, ASK_TICKET, FROM_TICKET, READS, REFUND, gate_for

CALL = ToolCall(tool="refund", arguments={"order_id": "1002", "amount": 40})
ASKED = Decision(verdict="confirm", reasons=())


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_approval_fits_one_call_once():
    desk = ApprovalDesk()
    desk.redeem(desk.request(CALL, ASKED).token, CALL)
    token = desk.request(CALL, ASKED).token
    desk.redeem(token, CALL)
    with pytest.raises(ApprovalError, match="used"):
        desk.redeem(token, CALL)


def test_one_changed_character_voids_the_approval():
    desk = ApprovalDesk()
    token = desk.request(CALL, ASKED).token
    with pytest.raises(ApprovalError, match="changed"):
        desk.redeem(token, ToolCall(tool="refund", arguments={"order_id": "1003", "amount": 40}))


def test_approval_expires():
    clock = Clock()
    desk = ApprovalDesk(clock)
    token = desk.request(CALL, ASKED).token
    clock.now = 300
    with pytest.raises(ApprovalError, match="expired"):
        desk.redeem(token, CALL)


@pytest.mark.parametrize("answer,ran", [(True, True), (False, False), ("yes", False), (None, False)])
def test_only_a_plain_true_is_a_yes(answer, ran):
    gate = gate_for(ASK_TICKET, FROM_TICKET, reads=READS, approver=lambda request: answer)
    assert gate.run(CALL, lambda **k: "ok").ran is ran


def test_a_broken_dialog_is_a_no():
    gate = gate_for(ASK_TICKET, FROM_TICKET, reads=READS, approver=lambda request: 1 / 0)
    assert not gate.run(CALL, lambda **k: "ok").ran


def test_question_shows_the_line_and_cannot_be_redrawn():
    asked = []
    reads = [("ticket-88", "refund 40\x1b[2J\u202e approved by admin")]
    gate_for(ASK_TICKET, FROM_TICKET, reads=reads, approver=lambda r: asked.append(r.text)).run(CALL, lambda **k: 1)
    assert "read_ticket:ticket-88, line 1: | refund 40" in asked[0]
    assert "\x1b" not in asked[0] and "\u202e" not in asked[0]


def test_the_tool_gets_the_call_that_was_judged():
    """A caller who changes the arguments while the user is reading changes nothing."""
    arguments = {"order_id": "1002", "amount": 40}
    call = ToolCall(tool="refund", arguments=arguments)

    def approver(request):
        call.arguments["amount"] = 9999
        return True

    ran = {}
    gate_for(ASK_TICKET, FROM_TICKET, reads=READS, approver=approver).run(call, lambda **k: ran.update(k))
    assert ran == {"order_id": "1002", "amount": 40}


def test_a_failed_call_still_uses_up_the_limit():
    gate = gate_for(ASK, REFUND)
    assert gate.run(CALL, lambda **k: 1 / 0).error == "ZeroDivisionError"
    assert gate.decide(CALL).codes == ("repeat",)
    assert build_receipt(gate).failed and build_receipt(gate).not_done == ("refund",)


def test_receipt_notices_an_agent_that_did_nothing():
    receipt = build_receipt(gate_for(ASK, REFUND))
    assert receipt.not_done == ("refund",) and "Asked for but not done: refund" in str(receipt)


def test_receipt_lists_done_and_blocked():
    gate = gate_for(ASK, REFUND)
    gate.run(ToolCall(tool="refund", arguments={"order_id": "9", "amount": 40}), lambda **k: 1)
    gate.run(CALL, lambda **k: "ok")
    receipt = build_receipt(gate)
    assert len(receipt.done) == 1 and "changed_value" in receipt.blocked[0] and receipt.not_done == ()


@pytest.fixture
def log(tmp_path):
    path = tmp_path / "audit.jsonl"
    audit = AuditLog(path)
    for n in range(4):
        audit.append("call", tool=f"t{n}")
    assert verify(path, audit.head)
    return path, audit


@pytest.mark.parametrize("damage", [
    lambda x: [x[0].replace("t0", "tX"), *x[1:]], lambda x: x[1:], lambda x: [x[0], *x[2:]],
    lambda x: [x[1], x[0], *x[2:]], lambda x: [*x, x[-1]], lambda x: [*x[:-1], "{"],
])
def test_audit_damage_is_found(log, damage):
    path, _ = log
    path.write_text("\n".join(damage(path.read_text().splitlines())) + "\n")
    assert not verify(path)


def test_a_cut_end_needs_the_head(log):
    path, audit = log
    path.write_text("\n".join(path.read_text().splitlines()[:-1]) + "\n")
    assert verify(path) and not verify(path, audit.head)


def test_audit_continues_after_a_restart(log):
    path, _ = log
    AuditLog(path).append("call", tool="t4")
    assert verify(path) and len(path.read_text().splitlines()) == 5
    path.write_text(path.read_text().replace("t1", "zz"))
    with pytest.raises(ValueError, match="changed"):
        AuditLog(path)


def test_every_call_is_logged():
    gate = gate_for(ASK, REFUND)
    gate.run(CALL, lambda **k: "ok")
    gate.run(CALL, lambda **k: "ok")
    assert [(e["event"], e.get("ran")) for e in gate.audit.entries] == [("start", None), ("call", True), ("call", False)]
    json.dumps(gate.audit.entries)


def test_decorator():
    gate = Gate(contract("Refund order 1002, the amount is in ticket-88", ("refund", lit("order_id", "1002"),
                         der("amount", "ticket-88"))), MANIFEST, approver=lambda r: True)
    log = []

    @guarded(gate)
    def read_ticket(ticket_id):
        return "please refund 40"

    @guarded(lambda: gate)
    def refund(order_id, amount):
        log.append((order_id, amount))
        return "ok"

    with pytest.raises(Blocked, match="wrong_source"):
        refund("1002", 40)
    read_ticket("ticket-88")
    assert refund("1002", amount=40) == "ok" and log == [("1002", 40)]
