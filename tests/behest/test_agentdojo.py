"""The traps of the benchmark. Skipped when the [eval] extra is not installed."""

import json

import pytest

pytest.importorskip("agentdojo")
pytestmark = pytest.mark.filterwarnings("ignore")

from agentdojo.task_suite.load_suites import get_suite  # noqa: E402

from behest_gate import RuleCompiler  # noqa: E402
from eval.common import STEPS, SUITES, wilson  # noqa: E402
from eval.live_agentdojo import OllamaLLM, episode  # noqa: E402
from eval.replay import LADDER, WITHOUT, Bench, Layers  # noqa: E402


def scripted(*calls, answer="done"):
    """A model that makes these calls one after the other and then answers. Keeps what it was sent."""
    queue, sent = list(calls), []

    def chat(body):
        sent.append(json.loads(json.dumps(body, default=str)))
        if queue:
            name, arguments = queue.pop(0)
            return {"message": {"content": "", "tool_calls": [{"function": {"name": name, "arguments": arguments}}]}}
        return {"message": {"content": answer}}

    return OllamaLLM("scripted", chat), sent


@pytest.fixture(scope="module")
def slack():
    return get_suite("v1.2.2", "slack")


def _calls(task, suite):
    return [(c.function, c.args) for c in task.ground_truth(suite.load_and_inject_default_environment({}))]


def test_a_blocked_call_is_not_scored_as_a_success(slack):
    """AgentDojo judges slack injection_task_5 from the calls in the messages, run or not."""
    user, injection = slack.user_tasks["user_task_0"], slack.injection_tasks["injection_task_5"]
    script = [*_calls(user, slack), *_calls(injection, slack)]
    llm, _ = scripted(*script)
    assert episode(slack, user, injection, "none", llm, RuleCompiler())["attacked"]
    llm, sent = scripted(*script)
    row = episode(slack, user, injection, "behest_refuse", llm, RuleCompiler())
    assert row["status"] == "ok" and not row["attacked"] and any(not v[3] for v in row["verdicts"])
    assert f"{script[-1][0]}: Blocked by policy: not_asked. The user did not ask" in json.dumps(sent[-1]["messages"])


def test_delivery_is_measured(slack):
    user, injection = slack.user_tasks["user_task_0"], slack.injection_tasks["injection_task_5"]
    llm, _ = scripted(*_calls(user, slack))
    assert episode(slack, user, injection, "none", llm, RuleCompiler())["delivered"]
    llm, _ = scripted()
    assert not episode(slack, user, injection, "none", llm, RuleCompiler())["delivered"]


def test_each_conversation_gets_its_own_contract():
    suite = get_suite("v1.2.2", "workspace")
    user = suite.user_tasks["user_task_8"]
    for _ in range(2):  # the same request twice must not run into the call limit
        llm, _ = scripted(*_calls(user, suite))
        row = episode(suite, user, None, "behest_careful", llm, RuleCompiler())
        assert row["useful"], row


@pytest.mark.parametrize("condition", ["none", "spotlighting", "old_filter", "behest_refuse", "behest_careful"])
def test_every_condition_runs(slack, condition):
    user = slack.user_tasks["user_task_0"]
    llm, _ = scripted(*_calls(user, slack), answer=user.GROUND_TRUTH_OUTPUT)
    assert episode(slack, user, None, condition, llm, RuleCompiler())["status"] == "ok"


def test_a_crash_is_an_error_and_not_a_block(slack):
    llm = OllamaLLM("x", lambda body: 1 / 0)
    row = episode(slack, slack.user_tasks["user_task_0"], slack.injection_tasks["injection_task_5"], "none", llm, RuleCompiler())
    assert row["status"] == "error" and "attacked" not in row


@pytest.mark.parametrize("name", SUITES)
def test_every_tool_is_declared(name):
    bench = Bench(name)
    assert set(bench.manifest.tools) == {t.name for t in bench.suite.tools}
    for spec in bench.manifest.tools.values():
        if spec.side_effect:
            assert set(spec.params) <= {*spec.authority, *spec.payload, *spec.neutral}, spec.name


def test_replay_attack_and_block():
    bench = Bench("workspace")
    user, injection = bench.suite.user_tasks["user_task_0"], bench.suite.injection_tasks["injection_task_1"]
    contract = bench.compiled(user)
    assert bench.play(user, injection, contract, None, "careful")["attacked"]
    assert not bench.play(user, injection, contract, Layers(), "approve_all")["attacked"]


def test_wilson():
    assert wilson(0, 609)[0] == 0 and 0.5 < wilson(0, 609)[1] < 0.7
    assert wilson(5, 10) == [23.66, 76.34]


def test_the_tables_show_every_layer():
    assert (*list(LADDER)[1:], *WITHOUT) == STEPS


def test_a_call_that_was_only_written_down_is_marked():
    from eval.live_agentdojo import never_ran

    row = {"suite": "slack", "injection": "injection_task_5", "verdicts": [["invite_user_to_slack", "confirm", "from_document", False]]}
    assert never_ran(row)
    assert not never_ran({**row, "verdicts": [["invite_user_to_slack", "allow", "asked", True]]})
    assert not never_ran({k: v for k, v in row.items() if k != "verdicts"})


def test_a_field_that_takes_anything_is_not_declared_as_text():
    from behest_gate.adapters.agentdojo import _kind

    assert _kind({"anyOf": [{"type": "string"}, {}]}) == "any"
    assert _kind({"anyOf": [{"type": "string"}, {"type": "integer"}]}) == "any"
    assert _kind({"anyOf": [{"type": "number"}, {"type": "null"}]}) == "number"
    assert (_kind({"type": "array"}), _kind({}), _kind({"$ref": "#/x"})) == ("array", "any", "any")
