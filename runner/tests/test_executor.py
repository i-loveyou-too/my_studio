import base64
import hashlib
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "services" / "api"))

from nyang_runner.executor import Executor, Refused, TicketBook, check_shape  # noqa: E402
from nyang_studio.chat.gate import ModelCallGate  # noqa: E402
from nyang_studio.chat.models import UserAction  # noqa: E402

SECRET = "paired-runner-token-0123456789"
PY = sys.executable


def make_cmd(gate, ctype, payload, conv="conv-1", expired=False):
    a = UserAction(kind="send" if ctype == "start_turn" else "steer", client_action_id="act-" + str(time.time_ns()),
                   origin="user_request")
    now = datetime.now(timezone.utc) - (timedelta(minutes=10) if expired else timedelta(0))
    t = gate.mint(a, ctype, conv, payload, now=now)
    return {"id": "q1", "run_id": "run-1", "conversation_id": conv, "provider": "codex", "command_type": ctype,
            "payload": payload, "ticket": {**t.body(), "signature": t.signature}}


@pytest.fixture
def setup(tmp_path):
    gate = ModelCallGate(secret=SECRET, model_calls_enabled=True)
    events = []
    ex = Executor(TicketBook(SECRET, tmp_path / "used.txt"), lambda c, r, raw: events.extend(raw), tmp_path / "att",
                  argv_override={"codex": [PY, "-I", str(ROOT / "tests" / "fake_codex_chat.py")]})
    return gate, ex, events, tmp_path


CODEX_PAYLOAD = {"transport": "codex_app_server", "steps": [
    {"method": "thread/start", "params": {"cwd": "/w", "sandbox": "workspace-write", "approvalPolicy": "on-request"}},
    {"method": "turn/start", "params": {"threadId": "{THREAD_ID}", "input": [{"type": "text", "text": "hi"}]}}]}


def wait_for(pred, t=5):
    end = time.time() + t
    while time.time() < end and not pred():
        time.sleep(0.05)


def test_valid_ticket_runs_codex_and_streams(setup):
    gate, ex, events, _ = setup
    ex.execute(make_cmd(gate, "start_turn", CODEX_PAYLOAD))
    wait_for(lambda: any(e.get("method") == "turn/completed" for e in events))
    assert any(e.get("method") == "item/agentMessage/delta" for e in events)
    for p in ex.codex.values():
        p.stop()


def test_refusals(setup):
    gate, ex, events, tmp = setup
    cmd = make_cmd(gate, "start_turn", CODEX_PAYLOAD)
    no_ticket = {**cmd, "ticket": None}
    with pytest.raises(Refused):
        ex.execute(no_ticket)
    forged = {**cmd, "ticket": {**cmd["ticket"], "signature": "0" * 64}}
    with pytest.raises(Refused):
        ex.execute(forged)
    edited = json.loads(json.dumps(cmd))
    edited["payload"]["steps"][1]["params"]["input"][0]["text"] = "something else"
    with pytest.raises(Refused):
        ex.execute(edited)
    with pytest.raises(Refused):
        ex.execute(make_cmd(gate, "start_turn", CODEX_PAYLOAD, expired=True))
    ex.execute(cmd)
    with pytest.raises(Refused):
        ex.execute(cmd)  # replay
    # used ids survive a Runner restart
    ex2 = Executor(TicketBook(SECRET, tmp / "used.txt"), lambda *a: None, tmp / "att")
    with pytest.raises(Refused):
        ex2.book.check(cmd)
    assert events == [] or all(isinstance(e, dict) for e in events)
    for p in ex.codex.values():
        p.stop()


def test_shape_rules_even_with_valid_ticket(setup):
    gate, ex, *_ = setup
    bad = {"transport": "codex_app_server", "steps": [{"method": "command/exec", "params": {}}]}
    with pytest.raises(Refused):
        ex.execute(make_cmd(gate, "start_turn", bad))
    unsafe = json.loads(json.dumps(CODEX_PAYLOAD))
    unsafe["steps"][0]["params"]["approvalPolicy"] = "never"
    with pytest.raises(Refused):
        check_shape({"command_type": "start_turn", "payload": unsafe})
    with pytest.raises(Refused):
        check_shape({"command_type": "start_turn", "payload": {"transport": "claude_print_stream",
                     "argv": ["claude", "-p", "--dangerously-skip-permissions"]}})
    with pytest.raises(Refused):
        check_shape({"command_type": "interrupt", "payload": {"transport": "agy_acp",
                     "notify": {"method": "session/prompt", "params": {}}}})
    # interrupt is free: no ticket needed
    check_shape({"command_type": "interrupt", "payload": {"transport": "codex_app_server",
                 "steps": [{"method": "turn/interrupt", "params": {}}]}})


def test_claude_with_image_attachment(setup):
    gate, ex, events, tmp = setup
    att = tmp / "att"
    att.mkdir()
    raw = b"\x89PNG fake"
    sha = hashlib.sha256(raw).hexdigest()
    (att / f"{sha[:16]}-s.png").write_bytes(raw)
    ex.argv["claude"] = [PY, "-I", str(ROOT / "tests" / "fake_claude_chat.py")]
    payload = {"transport": "claude_print_stream",
               "argv": ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json"],
               "cwd": str(tmp), "stdin_ndjson": [{"type": "user", "message": {"role": "user", "content": [
                   {"type": "text", "text": "봐줘"},
                   {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "{FILE_BASE64:%s}" % sha}}]}}]}
    ex.execute(make_cmd(gate, "start_turn", payload))
    wait_for(lambda: any(e.get("type") == "result" for e in events))
    assert any(e.get("type") == "assistant" and e["message"]["content"][0]["text"] == "image ok" for e in events)
    # a changed attachment file is refused
    (att / f"{sha[:16]}-s.png").write_bytes(b"tampered")
    with pytest.raises(Refused):
        ex.execute(make_cmd(gate, "start_turn", payload, conv="conv-2"))
