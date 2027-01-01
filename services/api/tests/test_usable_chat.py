"""Failures explained, Claude approvals, Runner status, first project, one-step start. No AI model is called."""
import json
import os
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from nyang_studio.__main__ import _default_ui
from nyang_studio.chat import stream
from test_chat import H, TOKEN, conv, env, svc  # noqa: F401

REPO = Path(__file__).resolve().parents[3]
RT = {"X-Runner-Token": TOKEN}


@pytest.fixture
def chat(env):  # noqa: F811
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True

    def start(name):
        _, cid = conv(c, emp, work, name, ws="live")
        r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "첫 줄\n둘째 줄"}, headers=H())
        assert r.status_code == 202, r.text
        return cid, r.json()["run_id"]

    def raw(cid, run, *msgs):
        r = c.post("/api/v1/runner/chat-events?workspace=live", headers=RT, json={"conversation_id": cid, "run_id": run, "raw": list(msgs)})
        assert r.status_code == 200, r.text

    def msgs(cid):
        return c.get(f"/api/v1/conversations/{cid}/messages?workspace=live").json()

    def status(cid):
        return next(x for x in c.get("/api/v1/conversations?workspace=live").json() if x["id"] == cid)
    return c, s, start, raw, msgs, status


@pytest.mark.parametrize("name,text,word", [("하치와레", "cli_missing: claude", "설치"), ("치이카와", "usage limit reached", "한도"),
                                            ("우사기", "Runner refused: ticket expired", "다시 보내"), ("하치와레", "Not logged in", "로그인")])
def test_failure_reason_is_shown(chat, name, text, word):
    _, _, start, raw, msgs, status = chat
    cid, run = start(name)
    raw(cid, run, {"nyang_runner": "failed", "message": text})
    last = msgs(cid)[-1]
    assert status(cid)["status"] == "failed" and last["data"]["message"] == text and word in last["data"]["help"]
    raw(cid, run, {"nyang_runner": "failed", "message": "again"})
    assert msgs(cid)[-1]["id"] == last["id"]  # one end, one card


def test_provider_failures_carry_their_message():
    assert stream.claude([{"type": "result", "subtype": "success", "is_error": True, "result": "limit"}])[0]["message"] == "limit"
    ev = stream.codex([{"method": "turn/completed", "params": {"turn": {"status": "failed", "error": {"message": "bad model"}}}}])
    assert ev == [{"kind": "run.failed", "message": "bad model"}]


ASK = {"type": "control_request", "request_id": "r1", "request": {"subtype": "can_use_tool", "tool_name": "Edit", "input": {
    "file_path": "/p/a.py", "old_string": "x", "new_string": "y"}, "permission_suggestions": [{"type": "setMode", "mode": "acceptEdits"}]}}


def test_claude_approval_round_trip(chat):
    c, s, start, raw, msgs, status = chat
    cid, run = start("하치와레")
    argv = s.take_commands()[0].payload["argv"]
    assert argv[argv.index("--permission-prompt-tool") + 1] == "stdio" and argv[argv.index("--permission-mode") + 1] == "default"
    raw(cid, run, {"type": "system", "subtype": "init", "session_id": "s"}, ASK)
    card = msgs(cid)[-1]
    assert card["text"] == "파일 고치기" and card["data"]["command"] == "/p/a.py" and card["data"]["detail"] == "- x\n+ y"
    assert card["data"]["options"] == ["approve", "approve_session", "deny"] and status(cid)["status"] == "waiting_approval"
    url, key = f"/api/v1/conversations/{cid}/approvals?workspace=live", card["data"]["approval_key"]
    assert c.post(url, json={"approval_key": key, "decision": "bypass"}, headers=H()).status_code == 422
    assert c.post(url, json={"approval_key": key, "decision": "approve"}, headers=H()).status_code < 300
    q = s.take_commands()[0]
    assert q.command_type == "approval_response" and q.ticket and status(cid)["status"] == "running"
    assert q.payload == {"transport": "claude_print_stream", "respond": {"request_id": "r1", "behavior": "allow"}}


def test_open_question_closes_with_its_run(chat):
    c, _, start, raw, msgs, _ = chat
    cid, run = start("하치와레")
    raw(cid, run, {"type": "system", "subtype": "init", "session_id": "s"}, ASK, {"nyang_runner": "interrupted"})
    key = next(m for m in msgs(cid) if m["role"] == "approval")["data"]["approval_key"]
    assert any(m["data"].get("decision") == "expired" for m in msgs(cid))
    r = c.post(f"/api/v1/conversations/{cid}/approvals?workspace=live", json={"approval_key": key, "decision": "approve"}, headers=H())
    assert r.status_code == 409


def test_stop_before_the_mac_took_it_unlocks_at_once(chat):
    c, _, start, _, _, status = chat
    cid, _ = start("치이카와")
    c.post(f"/api/v1/conversations/{cid}/interrupt?workspace=live", headers=H())
    assert status(cid)["status"] == "interrupted"


def test_runner_status(chat):
    c, s, *_ = chat
    get = lambda: c.get("/api/v1/settings?workspace=live").json()["runner"]  # noqa: E731
    assert get() == {"online": False, "chat": False, "seen_at": None, "clis": None}
    body = {"chat": False, "clis": {"codex": True, "claude": False, "agy": True}}
    assert c.post("/api/v1/runner/hello?workspace=live", json=body).status_code == 401
    c.post("/api/v1/runner/hello?workspace=live", json=body, headers=RT)
    assert get()["online"] and not get()["chat"] and get()["clis"]["claude"] is False
    c.get("/api/v1/runner/commands?workspace=live", headers=RT)
    assert get()["chat"]
    s.runner_at -= timedelta(minutes=2)
    assert not get()["online"] and not get()["chat"]


def test_add_folder_and_title(chat, tmp_path):
    c, _, start, _, _, status = chat
    cid, _ = start("치이카와")
    assert status(cid)["title"] == "첫 줄"
    pid = status(cid)["project_id"]
    url = f"/api/v1/projects/{pid}/roots?workspace=live"
    assert str(tmp_path.resolve()) in c.post(url, json={"root": str(tmp_path)}, headers=H()).json()["roots"]
    assert c.post(url, json={"root": "relative"}, headers=H()).status_code == 422


def test_screen_comes_with_serve_and_start_file(monkeypatch):
    assert _default_ui() == str(REPO / "apps" / "web")
    monkeypatch.setenv("NYANG_PUBLIC_HOST", "studio.example.com")
    assert _default_ui() is None  # on a server nginx serves the screen
    f = REPO / "start-nyang.command"
    assert os.access(f, os.X_OK) and subprocess.run(["bash", "-n", str(f)]).returncode == 0
    assert "-p " not in f.read_text(encoding="utf-8").replace("read -r -p", "")
