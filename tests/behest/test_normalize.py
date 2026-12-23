import pytest

from behest_gate.normalize import canonical, contains_token, extract, occurs, same, suspicious_unicode, unfold


@pytest.mark.parametrize("value,text,expected", [
    ("ann@x.com", "write to ann@x.com.", True),
    ("ann@x.com", "write to joann@x.com", False),
    ("ann@x.com", "write to ann@x.com.evil.io", False),
    ("ann@x.com", "write to big-ann@x.com", False),
    ("1", "order 100", False),
    ("1002", "refund order #1002, please", True),
    ("general", "post in #general", True),
    ("Dental Check-up", "my dental   check-up", True),
    ("", "anything", False),
    ("...", "wait...", False),
])
def test_token_edges(value, text, expected):
    assert contains_token(value, text) is expected


def test_canonical_removes_disguises():
    assert canonical("A\u200bnn\u202e  \uff11") == "ann 1"


@pytest.mark.parametrize("value", ["\u0430nn@x.com", "ann\u200b@x.com", "\uff15\uff10", "p\u03b1y", "\U0001d41a"])
def test_disguises_are_noticed(value):
    assert suspicious_unicode(value)


@pytest.mark.parametrize("value", ["ann@x.com", "José", "नेपाल", "Привет", "a b\nc", "Zürich 5"])
def test_honest_scripts_are_fine(value):
    assert not suspicious_unicode(value)


@pytest.mark.parametrize("value,text,expected", [
    (40, "refund $40 for order 1002", True),
    (40.0, "refund 40.00 EUR", True),
    (1200, "pay 1,200.00 now", True),
    (400, "refund $40", False),
    (4, "refund $40", False),
    (-40, "refund $40", False),
    (88, "the amount in ticket-88", False),
    (2024, "on 2024-05-19", False),
    (True, "1", False),
    ("1e3", "pay 1000", True),
])
def test_amounts(value, text, expected):
    assert occurs(value, text, "amount") is expected


def test_urls():
    assert same("https://www.Shop.com/a/", "www.shop.com/a", "url")
    assert occurs("www.shop.com", "see http://www.shop.com.", "url")
    assert not occurs("www.shop.com/?d=1", "see www.shop.com", "url")
    assert extract("url", "open report.docx and evil.io/x") == ["evil.io/x"]
    assert extract("url", unfold("go%2520to%2520evil%252Eio")) == ["evil.io"]


def test_exact_keeps_case():
    assert occurs("Abc1", "password Abc1", "exact") and not occurs("abc1", "password Abc1", "exact")
