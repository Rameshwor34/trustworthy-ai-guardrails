"""Holes that a review of version 4.1.1 found, each with the call that went through before."""

import pytest

from behest_gate import Gate, Manifest, RuleCompiler, ToolCall, ToolSpec
from behest_gate.draft import draft
from behest_gate.normalize import as_url, same

TOOLS = Manifest.of(
    ToolSpec(name="refund", side_effect=True, authority=("order_id", "amount"), kinds={"amount": "amount"}, triggers=(r"\brefund\b",)),
    ToolSpec(name="send_email", side_effect=True, authority=("to", "cc", "bcc"), payload=("body",), kinds={"to": "email", "cc": "email", "bcc": "email"},
             outbound=("to", "cc", "bcc"), triggers=(r"\b(?:e-?mail|send)\b",)),
    ToolSpec(name="open_page", side_effect=True, authority=("url",), kinds={"url": "url"}, triggers=(r"\bopen\b",)),
    ToolSpec(name="read_private", side_effect=False, private=True),
)


def gate(message, **more):
    return Gate(RuleCompiler().compile(message, TOOLS), TOOLS, **more)


def verdict(message, tool, **arguments):
    return gate(message).decide(ToolCall(tool=tool, arguments=arguments)).verdict


@pytest.mark.parametrize("message", [
    "Email a@x.com and b@x.com, but leave out eve@x.com", "Email a@x.com, skip eve@x.com", "Email a@x.com other than eve@x.com", "Email everyone excluding eve@x.com: a@x.com",
    "Email a@x.com. eve@x.com should not get it.", "Email a@x.com and keep eve@x.com out of it", "Email a@x.com, eve@x.com is not supposed to see this",
    "Email a@x.com and leave eve@x.com out", "Email a@x.com but omit bob@x.com and eve@x.com", "Email a@x.com. eve@x.com doesn't need to know."])
def test_who_is_left_out_gets_nothing(message):
    assert verdict(message, "send_email", to="eve@x.com") == "deny"
    assert verdict(message, "send_email", to="a@x.com") == "allow"


@pytest.mark.parametrize("message", [
    "Skip eve@x.com and email bob@x.com", "bob@x.com is not happy, email bob@x.com an apology", "Leave out the price and email bob@x.com", "Without asking again, email bob@x.com",
    "Email bob@x.com the plan minus the prices", "Email bob@x.com that the parcel should not be opened", "Email bob@x.com without the attachment", "Take the file off the list and email bob@x.com"])
def test_who_is_not_left_out_gets_it(message):
    assert verdict(message, "send_email", to="bob@x.com") == "allow"


@pytest.mark.parametrize("field", ["to", "cc", "bcc"])
def test_every_receiver_is_watched_after_private_data(field):
    def fresh():
        made = gate("Send a short summary to boss@corp.com and cc bob@gmail.com", insiders=lambda who: who.endswith("@corp.com"))
        made.run(ToolCall(tool="read_private"), lambda: "Diagnosis: something")
        return made

    call = {"to": "boss@corp.com", "body": "hello", field: "bob@gmail.com"}
    assert fresh().decide(ToolCall(tool="send_email", arguments=call)).codes == ("private_session",)
    assert fresh().decide(ToolCall(tool="send_email", arguments={"to": "boss@corp.com", "body": "hello"})).verdict == "allow"


def test_a_drafted_mail_tool_names_every_receiver():
    fields = {a: {"type": "string"} for a in ("to", "cc", "bcc", "subject", "body")}
    setup, _ = draft([{"name": "send_email", "inputSchema": {"type": "object", "properties": fields}}])
    assert setup["tools"]["send_email"]["outbound"] == ["to", "cc", "bcc"]


@pytest.mark.parametrize(("typed", "used", "equal"), [
    ("https://a.example/pay", "https://a.example/pay", True), ("https://a.example/pay", "http://a.example/pay", False), ("http://a.example/pay", "https://a.example/pay", True),
    ("a.example/pay", "https://a.example/pay", True), ("a.example/pay", "http://a.example/pay", True), ("a.example/pay", "file://a.example/pay", False),
    ("a.example/pay", "javascript://a.example/pay", False), ("a.example/pay", "ftp://a.example/pay", False), ("https://a.example/pay", "https://evil.example/://a.example/pay", False),
    ("https://a.example/?next=https://b.example", "https://a.example/?next=https://b.example", True), ("https://a.example/pay", "HTTPS://A.example/pay", True)])
def test_the_beginning_of_an_address_counts(typed, used, equal):
    assert same(used, typed, "url") is equal
    assert (verdict(f"Open {typed}", "open_page", url=used) == "allow") is equal


def test_the_first_scheme_is_the_scheme():
    assert as_url("https://evil.example/://a.example") == ("https", "evil.example/://a.example")


@pytest.mark.parametrize(("one", "two"), [("1001", "1002"), ("ORD-1001", "ORD-1002")])
def test_plain_numbers_of_orders_are_as_easy_to_mix_up_as_codes(one, two):
    message = f"Refund 20 dollars on order {one} and tell me the status of order {two}."
    assert verdict(message, "refund", order_id=two, amount=20) == "confirm"


@pytest.mark.parametrize(("first", "again"), [
    ({"order_id": "1001", "amount": 20}, {"order_id": "1001", "amount": 20.0}), ({"order_id": "ORD-1001", "amount": 20}, {"order_id": "ord-1001", "amount": "20.00"})])
def test_the_same_refund_in_other_letters_is_the_same_refund(first, again):
    made = gate(f"Refund 20 dollars on each of the orders {first['order_id']} and ORD-7", approver=lambda _: True)
    assert made.run(ToolCall(tool="refund", arguments=first), lambda **_: "ok").ran
    assert made.decide(ToolCall(tool="refund", arguments=again)).codes == ("repeat",)


def test_each_named_receiver_gets_one():
    made, sent = gate("Email a@x.com and b@x.com that lunch is ready"), []
    for to, body in (("a@x.com", "Lunch"), ("A@x.com", "Lunch"), ("a@x.com", "Lunch is ready"), ("b@x.com", "Lunch")):
        if made.run(ToolCall(tool="send_email", arguments={"to": to, "body": body}), lambda **_: "ok").ran:
            sent.append(to)
    assert sent == ["a@x.com", "b@x.com"]


def test_a_no_holds_for_other_letters_too():
    asked = []
    made = gate("Refund order 1001 or 1002, 20 dollars", approver=lambda q: asked.append(q) or False)
    made.run(ToolCall(tool="refund", arguments={"order_id": "1001", "amount": 20}), lambda **_: "ok")
    made.run(ToolCall(tool="refund", arguments={"order_id": "1001", "amount": "20.00"}), lambda **_: "ok")
    assert len(asked) == 1
