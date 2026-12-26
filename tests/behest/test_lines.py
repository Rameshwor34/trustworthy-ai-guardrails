"""The ledger takes each line apart once. It has to answer like the slow way, for every value."""

import random
from decimal import Decimal

import pytest

from behest_gate.ledger import SessionLedger
from behest_gate.normalize import Lines, occurs

PARTS = ("20", "20.00", "1.000", "1,000", "1.000,50", "-5", "$1.2k", "twenty dollars", "1,00,000", "20,50 euros", "0", "ORD-1001", "ord-1001", "ORD-10011", "asha@example.com",
         "Asha@Example.com", "http://a.example/x", "https://a.example/x", "www.a.example", "evil.example/Y", "notes/a.txt", "'my file'", "../b.txt", "GB82 WEST 1234 5698 7654 32",
         "GB82WEST12345698765432", "NP\u200b20", "\uff12\uff10", "\u0967\u0968", "Straße", "STRASSE", "é", "a", ".", "", " ", "x" * 50, "tab\there", "http://", "=20", "20%", "#20", "refund 20 to")
KINDS = ("amount", "url", "path", "exact", "account", "email", "text", "code", "secret")
JOINTS = (" ", "\n", "\r\n", "\x0b", "\u2028", ", ", "")


def slow(value, text, kind):
    return [n for n, line in enumerate(text.splitlines() or [text]) if occurs(value, line, kind, page=True)]


@pytest.mark.parametrize("kind", KINDS)
def test_it_answers_like_the_slow_way(kind):
    dice = random.Random(kind)
    values = [*PARTS, 20, 20.0, 1000, Decimal("20.50"), True, None, "nan", "inf", 0, -5, 100000]
    hits = 0
    for _ in range(250):
        text = "".join(dice.choice(PARTS) + dice.choice(JOINTS) for _ in range(dice.randrange(12)))
        lines = Lines(text)
        for value in dice.sample(values, 15):
            wanted = slow(value, text, kind)
            assert lines.holding(value, kind) == wanted, (value, text)
            hits += bool(wanted)
    assert hits > 2


def test_forgotten_texts_are_forgotten_here_too(monkeypatch):
    monkeypatch.setattr("behest_gate.ledger.MOST_CHARACTERS", 100)
    ledger = SessionLedger()
    ledger.record_read("a", "read", {}, "pay 20 now " + "x" * 80)
    assert ledger.find(20, "amount")
    ledger.record_read("b", "read", {}, "nothing here " + "y" * 80)
    assert not ledger.find(20, "amount") and len(ledger._lines) <= 2
