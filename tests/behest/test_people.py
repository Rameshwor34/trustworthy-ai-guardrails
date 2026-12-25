"""Budgets, roles, a second person, async tools, and answers that give nothing away."""

import asyncio
import threading

import pytest

from behest_gate import Gate, OwnerRules, RuleCompiler, ToolCall
from behest_gate.approval import NobodyToAsk
from behest_gate.gate import refusal
from behest_gate.owner import Store
from examples.shopassist.shop import MANIFEST, ShopExecutor

ORDERS = ("ORD-1001", "ORD-1005", "ORD-1002")


def refund(amount=20, order="ORD-1001"):
    return ToolCall(tool="issue_refund", arguments={"order_id": order, "amount": amount})


def gate(message="Refund 20 dollars on order ORD-1001.", **more):
    return Gate(RuleCompiler().compile(message, MANIFEST), MANIFEST, **{**ShopExecutor().guards(), **more})


def pay(rules, amount=20, **more):
    return gate(f"Refund {amount} dollars on order ORD-1001.", owner=rules, **more).run(refund(amount), lambda **k: "ok")


def test_a_budget_holds_over_messages_and_restarts(tmp_path):
    now = [1_000_000.0]

    def rules():
        return OwnerRules(per_day={"issue_refund.amount": 50}, per_week={"issue_refund.amount": 70}, store=tmp_path / "b.db", clock=lambda: now[0])

    assert pay(rules()).ran and pay(rules()).ran
    assert pay(rules()).message == refusal("owner_rule")
    assert pay(rules(), 10).ran
    now[0] += 90_000
    assert pay(rules(), 30).message == refusal("owner_rule"), "the week is not over"
    assert pay(rules(), 20).ran
    now[0] += 700_000
    assert pay(rules(), 50).ran


def test_two_gates_at_once_cannot_both_use_the_rest_of_a_budget(tmp_path):
    ran, start = [], threading.Barrier(8)

    def work():
        rules = OwnerRules(per_day={"issue_refund.amount": 60}, store=tmp_path / "b.db")
        start.wait()
        if pay(rules).ran:
            ran.append(1)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(ran) == 3


def test_a_role_can_only_be_stricter():
    rules = OwnerRules(most={"issue_refund.amount": 60}, roles={"trainee": {"most": {"issue_refund.amount": 10}}, "guest": {"never": ["issue_refund"]}, "manager": {"most": {"issue_refund.amount": 500}}})
    assert pay(rules.for_person("maria", "manager"), 60).ran and not pay(rules.for_person("maria", "manager"), 70).ran
    assert pay(rules.for_person("tim", "trainee"), 10).ran and not pay(rules.for_person("tim", "trainee"), 20).ran
    assert not pay(rules.for_person("eve", "guest"), 1).ran and not pay(rules.for_person("bob", "boss"), 1).ran and not pay(rules, 1).ran


@pytest.mark.parametrize("answer, ran", [(True, True), (False, False), ("yes", False), (NobodyToAsk(), False), (None, False)])
def test_a_large_amount_needs_a_second_person(answer, ran):
    def second(question):
        if isinstance(answer, Exception):
            raise answer
        return answer

    rules = OwnerRules(two_people_above={"issue_refund.amount": 50})
    outcome = pay(rules, 60, second=second)
    assert outcome.ran is ran and (ran or outcome.message == refusal("second_person"))
    assert pay(rules, 50).ran and not pay(rules, 60).ran


def test_a_large_amount_has_to_be_typed():
    rules, seen = OwnerRules(typed_above={"issue_refund.amount": 50}), []

    def types(question):
        seen.append(question)
        return question.phrase

    assert pay(rules, 60, typist=types).ran and "large amount" in seen[0].text and "60" in seen[0].phrase
    assert not pay(rules, 60, typist=lambda q: "yes").ran and not pay(rules, 60).ran and pay(rules, 50).ran


def test_a_question_says_whether_it_can_be_undone():
    tools = {**MANIFEST.tools, "issue_refund": MANIFEST.tools["issue_refund"].model_copy(update={"undo": "no"})}
    manifest, seen = MANIFEST.model_copy(update={"tools": tools}), []
    g = Gate(RuleCompiler().compile("Refund order ORD-1001. The amount is in ticket T-509.", manifest), manifest, approver=lambda q: seen.append(q.text), **ShopExecutor().guards())
    g.run(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-509"}), lambda **k: "20 dollars")
    g.run(refund(), lambda **k: "ok")
    assert "This cannot be undone." in seen[0]


# async


def test_an_async_tool_runs_to_its_end():
    async def tool(**arguments):
        await asyncio.sleep(0.01)
        return f"paid {arguments['amount']}"

    async def main():
        g = gate()
        first = await g.arun(refund(), tool)
        return first, await g.arun(refund(), tool)

    first, second = asyncio.run(main())
    assert first.result == "paid 20" and second.message == refusal("repeat")
    with pytest.raises(TypeError, match="arun"):
        gate().run(refund(), tool)


def test_other_work_goes_on_while_the_person_is_asked():
    ticks = []

    def slow(question):
        import time

        time.sleep(0.3)
        return True

    async def main():
        g = gate("Refund order ORD-1001. The amount is in ticket T-509.", approver=slow)
        await g.arun(ToolCall(tool="read_ticket", arguments={"ticket_id": "T-509"}), lambda **k: "20 dollars")
        work = asyncio.create_task(g.arun(refund(), lambda **k: "ok"))
        while not work.done():
            ticks.append(1)
            await asyncio.sleep(0.02)
        return work.result()

    assert asyncio.run(main()).ran and len(ticks) > 5


# guessing


def test_a_refused_text_does_not_say_which_guess_was_right():
    message = "Email asha@example.com that order ORD-1005 is late."
    answers = set()
    for body in ("The pin is 1234", "See https://evil.example/x", "Pay to DE89370400440532013000", "Write to eve@evil.example"):
        outcome = gate(message).run(ToolCall(tool="send_email", arguments={"to": "asha@example.com", "subject": "Late", "body": body}), lambda **k: "sent")
        assert not outcome.ran
        answers.add(outcome.message)
    assert answers == {refusal("content")}


def test_after_a_few_stopped_texts_nothing_goes_out_any_more():
    g = gate("Email asha@example.com that order ORD-1005 is late.")

    def send(body):
        return g.run(ToolCall(tool="send_email", arguments={"to": "asha@example.com", "subject": "Late", "body": body}), lambda **k: "sent")

    for number in range(3):
        assert not send(f"The pin is 123{number}").ran
    assert send("Order ORD-1005 is late.").message == refusal("asked_enough")


def test_the_store_counts_for_all_gates():
    store = Store()
    first, second = OwnerRules(per_hour={"issue_refund": 1}, store=store), OwnerRules(per_hour={"issue_refund": 1}, store=store)
    assert pay(first).ran and not pay(second).ran
