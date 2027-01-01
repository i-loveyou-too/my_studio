"""User rule (2026-12-29): no quota is spent except on work the user explicitly asked for.

These tests fail if anything in the server, adapters, Runner or probe could start a model
turn, prompt or paid call on its own.
"""
import ast
import re
import sys
from pathlib import Path

import pytest

from nyang_studio import policy
from nyang_studio.adapters import ADAPTERS
from nyang_studio.api.app import create_app
from nyang_studio.budget.guard import BudgetGuard
from nyang_studio.domain.models import BillingMode, ProviderKind as P

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "runner"))

from nyang_runner import agy_poller, claude_agents_poller, codex_bridge  # noqa: E402


def test_defaults_are_off():
    assert policy.POLICY.dispatch_enabled is False
    assert policy.POLICY.allow_model_turn_probes is False
    assert BudgetGuard().policy.auto_switch_to_api is False


@pytest.mark.parametrize("kind", [P.CODEX, P.CLAUDE_CODE, P.ANTIGRAVITY])
def test_dispatch_refused_by_default_and_without_user_task(kind, monkeypatch):
    ad = ADAPTERS[kind]
    with pytest.raises(policy.QuotaRuleViolation):
        ad.build_dispatch(prompt="x", cwd="/w", user_task_id="task-1")  # off by default, even with a task
    monkeypatch.setattr(policy.POLICY, "dispatch_enabled", True)
    with pytest.raises(policy.QuotaRuleViolation):
        ad.build_dispatch(prompt="x", cwd="/w")  # on, but not a user-issued task


@pytest.mark.parametrize("kind", list(P))
def test_probe_plans_never_cost_a_turn(kind):
    for step in ADAPTERS[kind].probe_plan():
        assert step.costs_model_turn is False, step.id
        joined = " ".join(step.argv)
        assert not re.search(r"(^| )(-p|--print|--prompt|-c|--continue|-r|--resume)( |$)", joined), step.id


def test_server_routes_that_start_work_are_only_the_chat_user_actions():
    """Model-cost routes are exactly the chat ones that need X-Nyang-User-Action (see test_chat.py)."""
    paths = create_app().openapi()["paths"]
    for path in paths:
        assert not re.search(r"dispatch|prompt|/turn|retry", path), path


def test_budget_never_reserves_api_spend_without_user_confirmation():
    g = BudgetGuard()
    d = g.request(key="auto-run-0001", billing_mode=BillingMode.API_METERED, estimated_max_krw=100)
    assert not d.allowed


def test_codex_bridge_only_sends_free_reads():
    assert codex_bridge.ALLOWED_METHODS == {"initialize", "initialized", "thread/list", "thread/loaded/list",
                                            "thread/read", "account/rateLimits/read"}
    b = codex_bridge.CodexBridge(lambda m: None, argv=["true"])
    for m in ("turn/start", "thread/start", "thread/resume", "thread/fork", "turn/steer", "review/start",
              "command/exec", "thread/compact", "anything/new"):
        with pytest.raises(PermissionError):
            b._send(m, {})


def test_pollers_only_run_free_commands():
    for bad in (["agy", "-p", "hi"], ["agy", "acp"], ["agy", "--print", "usage", "--json"]):
        with pytest.raises(PermissionError):
            agy_poller.check_argv(bad)
    agy_poller.check_argv(["agy", "usage", "--json"])
    for bad in (["claude", "-p", "hi"], ["claude", "-c"], ["claude", "-r", "x", "agents", "--json"]):
        with pytest.raises(PermissionError):
            claude_agents_poller.check_argv(bad)
    claude_agents_poller.check_argv(["claude", "agents", "--json"])


def _string_literals(path: Path) -> set[str]:
    return {n.value for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def test_runner_and_probe_code_contain_no_turn_starting_calls():
    """No runner/probe source may even spell a method or flag that starts a model turn,
    except inside the bridge's own refusal tests."""
    turn_starters = {"turn/start", "thread/start", "thread/resume", "turn/steer", "session/prompt",
                     "session/new", "-p", "--print", "--prompt"}
    # executor.py is the one place that may start a turn, and only with a verified ticket
    # (runner/tests/test_executor.py proves it refuses without one).
    files = [f for f in (ROOT / "runner" / "nyang_runner").glob("*.py") if f.name != "executor.py"]
    files.append(ROOT / "runner" / "probe" / "mac_probe.py")
    for f in files:
        lits = _string_literals(f)
        allowed = {"-p", "--print", "--prompt"} if f.name in ("agy_poller.py", "claude_agents_poller.py") else set()
        found = (lits & turn_starters) - allowed
        assert not found, (f.name, found)
