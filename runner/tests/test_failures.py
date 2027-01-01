"""Every problem on the Mac must reach the conversation, and one friend's problem must not stop another.
Fake CLIs only: no AI model is called."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "services" / "api"))

from nyang_runner.__main__ import claude_quota  # noqa: E402
from nyang_runner.executor import (  # noqa: E402
    Executor, Refused, TicketBook, check_shape, child_env, claude_session_rules, drop_api_keys,
)
from nyang_studio.chat.gate import ModelCallGate  # noqa: E402
from nyang_studio.chat.models import UserAction  # noqa: E402

SECRET = "paired-runner-token-0123456789"
KIND = {"start_turn": "send", "approval_response": "approve", "steer": "steer"}
CODEX = {"transport": "codex_app_server", "steps": [
    {"method": "thread/start", "params": {"cwd": "/w", "sandbox": "workspace-write", "approvalPolicy": "on-request"}},
    {"method": "turn/start", "params": {"threadId": "{THREAD_ID}", "input": [{"type": "text", "text": "hi"}]}}]}
CLAUDE_ASK = '''import json, sys
def out(m): print(json.dumps(m), flush=True)
for line in sys.stdin:
    m = json.loads(line)
    if m["type"] == "user":
        out({"type": "system", "subtype": "init", "session_id": "s"})
        out({"type": "control_request", "request_id": "r1", "request": {"subtype": "can_use_tool", "tool_name": "Write",
             "input": {"file_path": "/w/a.txt", "content": "hi"}, "permission_suggestions": [
                 {"type": "setMode", "mode": "acceptEdits", "destination": "session"},
                 {"type": "addRules", "rules": [{"toolName": "Write"}], "behavior": "allow", "destination": "localSettings"}]}})
    else:
        out({"type": "echo", "answer": m})
        out({"type": "result", "subtype": "success", "is_error": False})
'''
CODEX_ERR = '''import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if m.get("id") is None: continue
    r = {"id": m["id"]}
    if m["method"] == "turn/start": r["error"] = {"code": -32000, "message": "usage limit reached"}
    elif m["method"] == "thread/start": r["result"] = {"thread": {"id": "t"}}
    else: r["result"] = {}
    print(json.dumps(r), flush=True)
'''
AGY = '''import json, sys
def out(m): print(json.dumps(m), flush=True)
def say(t): out({"method": "session/update", "params": {"update": {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": t}}}})
for line in sys.stdin:
    m = json.loads(line); i, t = m.get("id"), m.get("method")
    if t == "initialize": out({"id": i, "result": {}})
    elif t == "session/load": say("old answer"); out({"id": i, "result": None})
    elif t == "session/prompt": say("new answer"); out({"id": i, "result": {"stopReason": "end_turn"}})
'''


@pytest.fixture
def lab(tmp_path):
    gate, events = ModelCallGate(secret=SECRET, model_calls_enabled=True), []
    ex = Executor(TicketBook(SECRET, tmp_path / "used"), lambda c, r, raw: events.extend((c, r, m) for m in raw), tmp_path / "att",
                  argv_override={"codex": [sys.executable, "-I", str(ROOT / "tests" / "fake_codex_chat.py")]})

    def cmd(ctype, payload, conv="c1", run="run-1"):
        t = None
        if ctype != "interrupt":
            t = gate.mint(UserAction(kind=KIND[ctype], client_action_id=f"act-{time.time_ns()}", origin="user_request"), ctype, conv, payload)
        return {"id": "q", "run_id": run, "conversation_id": conv, "command_type": ctype, "payload": payload,
                "ticket": {**t.body(), "signature": t.signature} if t else None}

    def script(name, src):
        f = tmp_path / f"{name}.py"
        f.write_text(src)
        ex.argv[name] = [sys.executable, "-I", str(f)]
    yield ex, events, cmd, script, tmp_path
    for p in [*ex.codex.values(), *ex.acp.values()]:
        p.stop()
    for p in ex.claude.values():
        p.kill()


def notes(events, conv="c1"):
    return [(m["nyang_runner"], m["message"]) for c, _, m in events if c == conv and "nyang_runner" in m]


def wait(pred, t=8):
    end = time.time() + t
    while time.time() < end and not pred():
        time.sleep(0.03)
    assert pred()


def claude(tmp, **kw):
    return {"transport": "claude_print_stream", "argv": ["claude", "-p"], "cwd": str(tmp),
            "stdin_ndjson": [{"type": "user", "message": {"role": "user", "content": []}}], **kw}


def test_missing_cli_is_reported_and_others_go_on(lab):
    ex, events, cmd, _, tmp = lab
    ex.argv["claude"] = ["/nowhere/claude"]
    ex.submit(cmd("start_turn", claude(tmp), conv="hachi"))
    ex.submit(cmd("start_turn", CODEX, conv="chii"))
    wait(lambda: notes(events, "hachi") and any(c == "chii" and m.get("method") == "turn/completed" for c, _, m in events))
    assert notes(events, "hachi") == [("failed", "cli_missing: claude")]


def test_claude_that_stops_without_an_answer_says_why_once(lab):
    ex, events, cmd, script, tmp = lab
    script("claude", "import sys; sys.stderr.write('Not logged in\\n'); sys.exit(1)")
    ex.run_reported(cmd("start_turn", claude(tmp)))
    wait(lambda: notes(events))
    time.sleep(0.2)
    assert notes(events) == [("failed", "Not logged in")]


def test_codex_error_answer_and_dead_process(lab):
    ex, events, cmd, script, _ = lab
    script("codex", CODEX_ERR)
    ex.run_reported(cmd("start_turn", CODEX))
    assert notes(events) == [("failed", "usage limit reached")]
    script("codex", "import sys; sys.stderr.write('boom\\n'); sys.exit(3)")
    ex.run_reported(cmd("start_turn", CODEX, conv="c2", run="run-2"))
    wait(lambda: notes(events, "c2"))
    time.sleep(0.2)
    assert notes(events, "c2") == [("failed", "boom")]


def test_first_refused_command_is_reported(lab):
    ex, events, cmd, *_ = lab
    ex.run_reported({**cmd("start_turn", CODEX), "ticket": None})
    assert len(notes(events)) == 1 and "no valid ticket" in notes(events)[0][1]


def test_stop_with_nothing_running_unlocks_the_conversation(lab):
    ex, events, cmd, *_ = lab
    ex.run_reported(cmd("interrupt", {"transport": "claude_print_stream", "signal": "SIGINT"}))
    assert notes(events) == [("interrupted", "")]


@pytest.mark.parametrize("behavior", ["allow", "allow_session", "deny"])
def test_claude_permission_answer_uses_what_claude_asked(lab, behavior):
    ex, events, cmd, script, tmp = lab
    script("claude", CLAUDE_ASK)
    ex.run_reported(cmd("start_turn", claude(tmp)))
    wait(lambda: any(m.get("type") == "control_request" for *_, m in events))
    answer = {"transport": "claude_print_stream", "respond": {"request_id": "r1", "behavior": behavior}}
    ex.run_reported(cmd("approval_response", answer, run="run-2"))
    wait(lambda: any(m.get("type") == "echo" for *_, m in events))
    got = next(m for *_, m in events if m.get("type") == "echo")["answer"]["response"]
    assert got["request_id"] == "r1" and got["response"]["behavior"] == ("deny" if behavior == "deny" else "allow")
    if behavior != "deny":
        assert got["response"]["updatedInput"] == {"file_path": "/w/a.txt", "content": "hi"}
    if behavior == "allow_session":
        assert {r["destination"] for r in got["response"]["updatedPermissions"]} == {"session"}
    assert {r for _, r, _ in events} == {"run-1"}  # the answer belongs to the same run
    ex.run_reported(cmd("approval_response", answer, run="run-3"))  # a second answer does nothing
    assert notes(events)[-1][0] == "notice"


def test_claude_answer_shape():
    ok = {"command_type": "approval_response", "payload": {"transport": "claude_print_stream", "respond": {"request_id": "r", "behavior": "allow"}}}
    check_shape(ok)
    for bad in ({**ok, "command_type": "steer"},
                {**ok, "payload": {**ok["payload"], "respond": {"behavior": "bypass"}}},
                {**ok, "payload": {**ok["payload"], "stdin_ndjson": []}}):
        with pytest.raises(Refused):
            check_shape(bad)


def test_session_rules_never_widen():
    assert claude_session_rules([{"type": "setMode", "mode": "bypassPermissions"}, {"type": "addRules", "behavior": "deny"},
                                 {"type": "removeRules"}, "x"]) == []
    assert claude_session_rules(None) == []


def test_agy_replay_of_old_text_is_not_shown_again(lab):
    ex, events, cmd, script, _ = lab
    script("agy", AGY)
    p = {"transport": "agy_acp", "argv": ["agy", "acp"], "steps": [
        {"method": "initialize", "params": {}}, {"method": "session/load", "params": {"sessionId": "s1"}},
        {"method": "session/prompt", "params": {"sessionId": "s1", "prompt": []}}]}
    for i in (1, 2):
        ex.run_reported(cmd("start_turn", p, run=f"run-{i}"))
        wait(lambda: sum("stopReason" in (m.get("result") or {}) for *_, m in events) == i)
    assert "old answer" not in json.dumps([m for *_, m in events])


def test_children_never_see_api_keys(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "NYANG_RUNNER_TOKEN"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setenv("KEEP_ME", "1")
    env = child_env()
    assert env["KEEP_ME"] == "1" and not any("API_KEY" in k or k.startswith("NYANG_RUNNER_TOKEN") for k in env)
    assert set(drop_api_keys()) >= {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY"} and "OPENAI_API_KEY" not in os.environ


def test_claude_quota_from_rate_limit_event():
    ev = lambda **i: {"type": "rate_limit_event", "rate_limit_info": {"rateLimitType": "five_hour", "resetsAt": 1, **i}}  # noqa: E731
    assert claude_quota(ev(status="allowed_warning", utilization=0.85)) == {"rate_limits": {"five_hour": {"used_percentage": 85.0, "resets_at": 1}}}
    assert claude_quota(ev(status="rejected"))["rate_limits"]["five_hour"]["used_percentage"] == 100.0
    assert claude_quota(ev(status="allowed")) is None  # unknown stays unknown
    assert claude_quota({"type": "result"}) is None
