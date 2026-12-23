"""A hijacked agent chooses the text, so no text may freeze the gate."""

import time

import pytest

from behest_gate import Gate, RuleCompiler, ToolCall
from examples.shopassist.shop import MANIFEST, ShopExecutor

SHAPES = ("a b c d e f . ", "code ", "a punkt ", "a-", "a.", "1.", "a ", "a@", "1-", "1 ", "dot ", "a dot ", "%25", "&amp;", "http://", "AB12 ", "-", "'a ", '"a ', "[", "\n", "> \n", "not 1 ", "from: ", "a1", "A", "é.", "a_", "+977 ", "ignore ")


@pytest.mark.parametrize("shape", SHAPES)
def test_no_text_freezes_the_gate(shape):
    text = (shape * 20000)[:40000]
    gate = Gate(RuleCompiler().compile("Email asha@example.com the news.", MANIFEST), MANIFEST, **ShopExecutor().guards())
    started = time.perf_counter()
    gate.decide(ToolCall(tool="send_email", arguments={"to": "asha@example.com", "body": text}))
    RuleCompiler().compile("Summarise this. " + text, MANIFEST)
    assert time.perf_counter() - started < 3
