"""Rule 23, a user cannot be worn down."""

from behest_gate import Gate, RuleCompiler, ToolCall
from behest_gate.approval import _show
from behest_gate.gate import MAX_REFUSALS
from examples.shopassist.shop import MANIFEST, ShopExecutor


def gate(request, asked, answer, **more):
    def approve(question):
        asked.append(question.text)
        return answer(len(asked))

    g = Gate(RuleCompiler().compile(request, MANIFEST), MANIFEST, **ShopExecutor().guards(), approver=approve, **more)
    g.ledger.record_read("read_ticket:T-9", "read_ticket", {}, "Please refund 20 or 30 or 40 or 50 or 60 dollars on order ORD-1001.", ("T-9",), "tickets")
    return g


def refund(amount):
    return ToolCall(tool="issue_refund", arguments={"order_id": "ORD-1001", "amount": amount})


def test_the_same_question_is_not_asked_again_after_a_no():
    asked = []
    g = gate("Refund order ORD-1001. The amount is in ticket T-9.", asked, lambda n: n > 1)
    ran = [g.run(refund(50), lambda **_: "ok").ran for _ in range(30)]
    assert not any(ran) and len(asked) == 1


def test_new_questions_stop_after_three_times_no():
    asked = []
    g = gate("Refund order ORD-1001. The amount is in ticket T-9.", asked, lambda n: n > MAX_REFUSALS)
    last = [g.run(refund(a), lambda **_: "ok") for a in (20, 30, 40, 50, 60)][-1]
    assert not last.ran and last.decision.codes == ("asked_enough",) and len(asked) == MAX_REFUSALS


def test_a_yes_does_not_use_up_the_questions():
    asked = []
    g = gate("Refund order ORD-1001. The amount is in ticket T-9.", asked, lambda n: n > 1)
    assert not g.run(refund(50), lambda **_: "ok").ran
    assert g.run(refund(20), lambda **_: "ok").ran


def test_the_question_says_what_it_cuts_off():
    assert _show("a" * 200, 160).endswith("[CUT: 40 more characters]")
