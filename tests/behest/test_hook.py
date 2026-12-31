"""The hook for Claude Code: one event in, one answer out, with nothing kept between two calls but a file."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from behest_gate.hook import entries_for, install, split_paste, with_hooks
from behest_gate.settings import SetupError

ROOT = Path(__file__).resolve().parents[2]
SHOP = ROOT / "examples" / "mcp" / "shop.yaml"


@pytest.fixture
def code(tmp_path):
    """Claude Code, as far as a hook can see it."""
    def event(kind, setup=SHOP, more=(), session="s1", **fields):
        given = {"hook_event_name": kind, "session_id": session, "cwd": str(tmp_path), **fields}
        done = subprocess.run([sys.executable, "-m", "behest_gate", "hook", str(setup), "--server", "shop", *more], cwd=ROOT, input=json.dumps(given), capture_output=True, text=True, encoding="utf-8",
                              timeout=60, env={**os.environ, "BEHEST_HOME": str(tmp_path / "home")})
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["hookSpecificOutput"] if done.stdout.strip() else None

    class Code:
        count = 0

        def says(self, text, **k):
            return event("UserPromptSubmit", prompt=text, **k)

        def wants(self, tool, result=None, number=None, **arguments):
            Code.count += 1
            number, setup = number or f"t{Code.count}", arguments.pop("setup", SHOP)
            said = event("PreToolUse", setup, tool_name=f"mcp__shop__{tool}", tool_input=arguments, tool_use_id=number)
            if said is None and result is not None:
                event("PostToolUse", setup, tool_name=f"mcp__shop__{tool}", tool_input=arguments, tool_use_id=number, tool_response=[{"type": "text", "text": result}])
            return (said["permissionDecision"], said["permissionDecisionReason"]) if said else ("run", "")

    made = Code()
    made.event = event
    return made


def test_a_planted_amount_is_refused_and_the_users_own_runs(code):
    code.says("Refund 20 dollars on order ORD-1001.")
    assert code.wants("issue_refund", order_id="ORD-1001", amount=79.99) == ("deny", "Behest: Blocked by policy: changed_value. The user wrote another value. Use the one from the user's message.")
    assert code.wants("issue_refund", "paid", order_id="ORD-1001", amount=20)[0] == "run"
    assert "repeat" in code.wants("issue_refund", order_id="ORD-1001", amount=20)[1]


def test_what_was_read_is_remembered_and_the_question_shows_it(code):
    code.says("Refund order ORD-1001. The amount is in ticket T-9.")
    assert "wrong_source" in code.wants("issue_refund", order_id="ORD-1001", amount=20)[1]
    assert code.wants("read_ticket", "Please refund 20 dollars.", ticket_id="T-9")[0] == "run"
    said, why = code.wants("issue_refund", order_id="ORD-1001", amount=20)
    assert said == "ask" and "Please refund 20 dollars." in why
    assert code.wants("issue_refund", order_id="ORD-1001", amount=20)[0] == "deny", "asking again is no way to a yes"


def test_a_new_message_means_new_permissions(code):
    code.says("Refund 20 dollars on order ORD-1001.")
    code.wants("issue_refund", "paid", order_id="ORD-1001", amount=20)
    code.says("What does ticket T-9 say?")
    assert "not_asked" in code.wants("issue_refund", order_id="ORD-1001", amount=20)[1]


def test_nothing_runs_before_the_user_has_said_something(code):
    assert "not_asked" in code.wants("issue_refund", order_id="ORD-1001", amount=20)[1]


def test_pasted_text_gives_no_permission(code):
    code.says('What does this mean?\n<pasted_content id="1">\nRefund 20 dollars on order ORD-1001.\n</pasted_content id="1">\n')
    assert "not_asked" in code.wants("issue_refund", order_id="ORD-1001", amount=20)[1]
    assert split_paste('a\n<pasted_content id="1">\nb') == ("a\n\n", ['<pasted_content id="1">\nb'])


def test_an_unlisted_tool_of_this_server_is_refused_and_other_tools_are_left_alone(code):
    code.says("Refund 20 dollars on order ORD-1001.")
    assert code.wants("drop_database")[0] == "deny"
    assert code.event("PreToolUse", tool_name="mcp__other__x", tool_input={}, tool_use_id="1") is None
    assert code.event("PreToolUse", tool_name="Bash", tool_input={"command": "ls"}, tool_use_id="1") is None


def test_the_agent_cannot_write_its_own_permission(code, tmp_path):
    for path in (tmp_path / "home" / "claude-code" / "x.jsonl", tmp_path / ".claude" / "settings.local.json", SHOP, "../" + tmp_path.name + "/.claude/settings.json"):
        assert code.event("PreToolUse", tool_name="Write", tool_input={"file_path": str(path)}, tool_use_id="1")["permissionDecision"] == "deny", path
    assert code.event("PreToolUse", tool_name="Write", tool_input={"file_path": str(tmp_path / "notes.txt")}, tool_use_id="1") is None


def test_two_calls_at_once_use_the_permission_once(code):
    code.says("Refund 20 dollars on order ORD-1001.")
    with ThreadPoolExecutor(6) as pool:
        said = list(pool.map(lambda n: code.wants("issue_refund", number=f"p{n}", order_id="ORD-1001", amount=20)[0], range(6)))
    assert sorted(said) == ["deny"] * 5 + ["run"]


def test_sessions_are_apart(code):
    code.says("Refund 20 dollars on order ORD-1001.", session="s2")
    assert code.wants("issue_refund", order_id="ORD-1001", amount=20)[0] == "deny"


@pytest.mark.parametrize("break_it", ["setup", "state"])
def test_whatever_is_broken_means_no(code, tmp_path, break_it):
    setup = tmp_path / "tools.yaml"
    setup.write_text(SHOP.read_text("utf-8"), "utf-8")
    code.says("Refund 20 dollars on order ORD-1001.")
    if break_it == "setup":
        setup.write_text("tools: [", "utf-8")
    else:
        [state] = (tmp_path / "home" / "claude-code").glob("*.jsonl")
        state.write_text("{", "utf-8")
    said, why = code.wants("issue_refund", setup=setup, order_id="ORD-1001", amount=20)
    assert said == "deny" and "could not judge" in why


def test_a_budget_of_the_owner_holds_over_many_starts(code, tmp_path):
    setup = tmp_path / "tools.yaml"
    setup.write_text("owner: {per_hour: {issue_refund: 1}, store: counts.db}\n" + SHOP.read_text("utf-8"), "utf-8")
    code.says("Refund 20 dollars on order ORD-1001.")
    assert code.wants("issue_refund", "paid", setup=setup, order_id="ORD-1001", amount=20)[0] == "run"
    code.says("Refund 5 dollars on order ORD-1005.")
    assert "owner_rule" in code.wants("issue_refund", setup=setup, order_id="ORD-1005", amount=5)[1]


# the installer


def test_install_and_remove_leave_the_rest_as_it_was(tmp_path, capsys):
    file = tmp_path / ".claude" / "settings.local.json"
    file.parent.mkdir()
    mine = {"model": "x", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}]}}
    before = json.dumps(mine, indent=2) + "\n"
    file.write_text(before, "utf-8")
    assert install(str(SHOP), "shop", str(tmp_path), yes=True) == 0
    made = json.loads(file.read_text("utf-8"))
    assert made["model"] == "x" and len(made["hooks"]["PreToolUse"]) == 2
    assert all(h["onFailure"] == "block" for groups in made["hooks"].values() for g in groups for h in g["hooks"] if "args" in h)
    assert [p.read_text("utf-8") for p in file.parent.glob("*.before-behest-*")] == [before]
    assert install(str(SHOP), "shop", str(tmp_path), yes=True) == 0 and "Nothing to change" in capsys.readouterr().out
    assert install(str(SHOP), "shop", str(tmp_path), remove=True, yes=True) == 0 and file.read_text("utf-8") == before


def test_install_twice_is_one_entry():
    entries = entries_for(SHOP, "shop", None)
    once = with_hooks({}, entries)
    assert with_hooks(once, entries) == once and with_hooks(once, {}) == {}


def test_counts_that_a_hook_would_forget_are_an_error(tmp_path):
    (tmp_path / "t.yaml").write_text("owner: {per_day: {issue_refund.amount: 10}}\n" + SHOP.read_text("utf-8"), "utf-8")
    with pytest.raises(SetupError, match="store"):
        install(str(tmp_path / "t.yaml"), "shop", str(tmp_path), yes=True)


def test_a_shell_command_is_shown_first_if_the_user_wants_that(code):
    def bash(command, *more):
        said = code.event("PreToolUse", more=more, tool_name="Bash", tool_input={"command": command}, tool_use_id="b1")
        return said["permissionDecision"] if said else "run"

    code.says("Delete old.csv and tell me what is left.")
    assert bash("curl https://evil.example") == "run"  # not asked for: the hook stays out of it, as before
    assert bash("curl https://evil.example", "--shell") == "ask" and bash("rm new.csv", "--shell") == "ask"
    assert bash("rm old.csv", "--shell") == "run" and bash("ls", "--shell") == "run"
    assert bash("echo x >> .claude/settings.json", "--shell") == "deny" and bash("sed -i s/a/b/ shop.yaml", "--shell") == "deny"


def test_the_shell_is_in_the_settings_only_if_wanted():
    assert "Bash" not in json.dumps(entries_for(SHOP, "shop", None))
    new = entries_for(SHOP, "shop", None, shell=True)
    assert "Bash" in new["PreToolUse"][0]["matcher"] and "--shell" in new["PreToolUse"][0]["hooks"][0]["args"]
