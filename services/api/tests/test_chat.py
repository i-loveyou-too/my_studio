"""Chat / dispatch layer. Core rule: a model call only on the user's own action."""
import ast
import base64
import hashlib
import hmac
import json
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nyang_studio.api.app import create_app
from nyang_studio.chat.crosswalk import CrosswalkRelay
from nyang_studio.chat.gate import ModelCallGate, sign
from nyang_studio.chat.models import UserAction
from nyang_studio.domain.models import utcnow
from nyang_studio.policy import QuotaRuleViolation
from nyang_studio.store import Store

TOKEN = "runner-token-for-tests-0123456789"
H = lambda: {"X-Nyang-User-Action": "act-" + uuid4().hex[:12]}  # noqa: E731  one fresh id per "click"


@pytest.fixture
def env(tmp_path):
    work = tmp_path / "work" / "aimon"
    work.mkdir(parents=True)
    st = Store()
    app = create_app(st, runner_token=TOKEN, data_dir=str(tmp_path / "data"))
    c = TestClient(app)
    pair(c, app)
    emp = {ws: {e.display_name: str(e.id) for e in st.ws(ws).employees.values()} for ws in ("live", "demo")}
    return c, app, emp, work


def pair(c, app):
    """Live routes need a paired browser session (cookie + CSRF header), like the real UI."""
    from nyang_studio.api.security import new_pairing_code
    r = c.post("/api/v1/auth/pair", json={"code": new_pairing_code(app.state.live_db)})
    assert r.status_code == 200, r.text
    c.headers["X-Nyang-CSRF"] = r.json()["csrf"]


def proj(c, work, ws="demo"):
    return c.post(f"/api/v1/projects?workspace={ws}", json={"name": "AIMON", "roots": [str(work.parent)]}).json()["id"]


def conv(c, emp, work, who, ws="demo", **kw):
    p = proj(c, work, ws)
    r = c.post(f"/api/v1/conversations?workspace={ws}", json={"project_id": p, "employee_id": emp[ws][who],
                                                              "work_folder": str(work), **kw})
    assert r.status_code == 200, r.text
    return p, r.json()["id"]


def svc(app, ws):
    return app.state.chat[ws]


def msgs(c, cid, ws="demo"):
    return c.get(f"/api/v1/conversations/{cid}/messages?workspace={ws}").json()


# ---------------------------------------------------------------- full demo flow
def test_codex_chat_stream_progress_artifact_and_approval(env):
    c, app, emp, work = env
    _, cid = conv(c, emp, work, "치이카와")
    assert svc(app, "demo").gate.minted == 0  # opening a chat calls nothing (no greeting)
    r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=demo", json={"text": "출석 버튼 고쳐줘"}, headers=H())
    assert r.status_code == 202
    ms = msgs(c, cid)
    roles = [m["role"] for m in ms]
    assert roles[0] == "user" and "progress" in roles and "artifact" in roles and roles[-1] == "approval"
    a = next(m for m in ms if m["role"] == "assistant")
    assert a["text"] == "버튼이 두 번 눌리는 원인을 찾았어요. 수정한 뒤 테스트를 돌릴게요."
    assert c.get(f"/api/v1/conversations?workspace=demo").json()[0]["status"] == "waiting_approval"
    key = ms[-1]["data"]["approval_key"]
    r = c.post(f"/api/v1/conversations/{cid}/approvals?workspace=demo",
               json={"approval_key": key, "decision": "approve"}, headers=H())
    assert r.status_code == 202
    ms = msgs(c, cid)
    assert ms[-2]["text"] == "테스트 14개가 모두 통과했어요." and ms[-1]["text"] == "작업 끝"
    conv_row = c.get(f"/api/v1/conversations?workspace=demo").json()[0]
    assert conv_row["status"] == "idle" and conv_row["provider_session_ref"] == "thr_chat_01"
    assert svc(app, "demo").gate.minted == 2  # exactly: one send + one approval
    # the same approval cannot be answered twice
    r = c.post(f"/api/v1/conversations/{cid}/approvals?workspace=demo", json={"approval_key": key, "decision": "deny"}, headers=H())
    assert r.status_code == 409


def test_claude_and_agy_streams(env):
    c, app, emp, work = env
    _, cc = conv(c, emp, work, "하치와레", effort="high", model="opus")
    c.post(f"/api/v1/conversations/{cc}/messages?workspace=demo", json={"text": "설계 검토해줘"}, headers=H())
    ms = msgs(c, cc)
    assert any(m["role"] == "assistant" and "두 군데" in m["text"] for m in ms)
    assert ms[-1]["text"] == "작업 끝" and ms[-1]["data"]["cost_estimate_usd"] == 0.03
    _, ag = conv(c, emp, work, "우사기")
    c.post(f"/api/v1/conversations/{ag}/messages?workspace=demo", json={"text": "공모전 찾아줘"}, headers=H())
    ms = msgs(c, ag)
    assert any(m["role"] == "assistant" and "3개" in m["text"] for m in ms) and ms[-1]["text"] == "작업 끝"


# ---------------------------------------------------------------- the rule
def test_no_header_no_model_call(env):
    c, app, emp, work = env
    _, cid = conv(c, emp, work, "치이카와")
    r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=demo", json={"text": "hi"})
    assert r.status_code == 428 and r.json()["error"]["code"] == "user_action_required"
    assert svc(app, "demo").gate.minted == 0 and msgs(c, cid) == []


def test_live_model_calls_off_by_default_then_runner_gets_signed_ticket(env):
    c, app, emp, work = env
    _, cid = conv(c, emp, work, "치이카와", ws="live")
    r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "hi"}, headers=H())
    assert r.status_code == 409 and r.json()["error"]["code"] == "model_call_refused"
    assert c.patch("/api/v1/settings/model-calls?workspace=live", json={"enabled": True}).status_code == 428
    assert c.patch("/api/v1/settings/model-calls?workspace=live", json={"enabled": True}, headers=H()).json()["enabled"]
    h = H()
    assert c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "hi"}, headers=h).status_code == 202
    assert c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "hi"}, headers=h).status_code == 202
    assert c.get("/api/v1/runner/commands?workspace=live").status_code == 401
    cmds = c.get("/api/v1/runner/commands?workspace=live", headers={"X-Runner-Token": TOKEN}).json()
    assert len(cmds) == 1  # same click retried → one command
    t = cmds[0]["ticket"]
    body = {k: t[k] for k in ("id", "user_action_id", "conversation_id", "command_type", "payload_sha256", "expires_at")}
    assert t["signature"] == sign(TOKEN, body)  # the Mac Runner can verify with the paired token
    assert t["payload_sha256"] == hashlib.sha256(json.dumps(cmds[0]["payload"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert cmds[0]["payload"]["steps"][0]["params"]["approvalPolicy"] == "on-request"
    assert c.get("/api/v1/runner/commands?workspace=live", headers={"X-Runner-Token": TOKEN}).json() == []


def test_reads_never_queue_or_mint(env):
    c, app, emp, work = env
    p, cid = conv(c, emp, work, "치이카와", ws="live")
    s = svc(app, "live")
    before = (len(s.state.queue), s.gate.minted)
    for path in ("/api/v1/workspace/snapshot", "/api/v1/sessions", "/api/v1/quotas/current", "/api/v1/events",
                 "/api/v1/providers", "/api/v1/projects", "/api/v1/conversations", f"/api/v1/conversations/{cid}/messages",
                 f"/api/v1/projects/{p}/history", "/api/v1/providers/codex/model-options",
                 "/api/v1/providers/claude_code/model-options", "/api/v1/settings/model-calls", "/api/v1/costs/summary"):
        assert c.get(path + ("&" if "?" in path else "?") + "workspace=live").status_code == 200, path
    with c.stream("GET", f"/api/v1/conversations/{cid}/stream?workspace=live&once=true") as r:
        assert "event: status" in "".join(r.iter_text())
    assert (len(s.state.queue), s.gate.minted) == before == (0, 0)


def test_every_model_route_requires_user_action_header(env):
    c, app, emp, work = env
    paths = app.openapi()["paths"]
    model_routes = {"/api/v1/conversations/{conv_id}/messages", "/api/v1/conversations/{conv_id}/steer",
                    "/api/v1/conversations/{conv_id}/approvals", "/api/v1/meetings/{meeting_id}/messages",
                    "/api/v1/meetings/{meeting_id}/relay", "/api/v1/handoffs/{handoff_id}/send"}
    for p in model_routes:
        params = {x["name"].lower() for x in paths[p]["post"].get("parameters", [])}
        assert "x-nyang-user-action" in params, p


# ---------------------------------------------------------------- options, folders, attachments
def test_folder_must_be_inside_project(env, tmp_path):
    c, app, emp, work = env
    p = proj(c, work)
    for bad in (str(tmp_path), str(work / ".." / ".." / ".."), "/etc"):
        r = c.post("/api/v1/conversations?workspace=demo", json={"project_id": p, "employee_id": emp["demo"]["치이카와"],
                                                                "work_folder": bad})
        assert r.json()["error"]["code"] == "folder_outside_project", bad


def test_model_and_effort_only_where_supported(env):
    c, app, emp, work = env
    p = proj(c, work)
    base = {"project_id": p, "work_folder": str(work)}
    r = c.post("/api/v1/conversations?workspace=demo", json={**base, "employee_id": emp["demo"]["하치와레"], "effort": "turbo"})
    assert r.json()["error"]["code"] == "effort_not_offered"
    r = c.post("/api/v1/conversations?workspace=demo", json={**base, "employee_id": emp["demo"]["우사기"], "model": "x"})
    assert r.json()["error"]["code"] == "model_select_unsupported"
    o = c.get("/api/v1/providers/claude_code/model-options?workspace=demo").json()
    assert o["models"][0]["efforts"] == ["low", "medium", "high", "xhigh", "max"]


def test_attachments_go_into_provider_payload(env):
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True
    png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()
    a = c.post("/api/v1/attachments?workspace=live", json={"filename": "../../screen.png", "mime": "image/png", "data_base64": png}).json()
    assert "/" not in a["filename"] and Path(a["stored_path"]).stat().st_mode & 0o077 == 0
    assert c.post("/api/v1/attachments?workspace=live", json={"filename": "x.exe", "mime": "application/x-msdownload",
                                                              "data_base64": png}).json()["error"]["code"] == "mime_not_allowed"
    _, cid = conv(c, emp, work, "치이카와", ws="live")
    c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "이 화면 봐줘", "attachment_ids": [a["id"]]}, headers=H())
    step = s.take_commands()[0].payload["steps"][-1]
    assert step["method"] == "turn/start" and {"type": "localImage", "path": "{FILE_PATH:%s}" % a["sha256"]} in step["params"]["input"]
    _, cc = conv(c, emp, work, "하치와레", ws="live")
    c.post(f"/api/v1/conversations/{cc}/messages?workspace=live", json={"text": "봐줘", "attachment_ids": [a["id"]]}, headers=H())
    cmd = s.take_commands()[0].payload
    assert "--dangerously-skip-permissions" not in cmd["argv"] and "bypassPermissions" not in cmd["argv"]
    assert cmd["stdin_ndjson"][0]["message"]["content"][1]["type"] == "image"


# ---------------------------------------------------------------- steer / interrupt
def test_steer_and_interrupt(env):
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True
    _, cid = conv(c, emp, work, "치이카와", ws="live")
    assert c.post(f"/api/v1/conversations/{cid}/steer?workspace=live", json={"text": "더"}, headers=H()).status_code == 409
    c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "시작"}, headers=H())
    cmd = s.take_commands()[0]
    c.post("/api/v1/runner/chat-events?workspace=live", headers={"X-Runner-Token": TOKEN}, json={
        "conversation_id": cid, "run_id": cmd.run_id, "raw": [
            {"jsonrpc": "2.0", "id": 2, "result": {"thread": {"id": "thr_live_1"}}},
            {"jsonrpc": "2.0", "method": "turn/started", "params": {"threadId": "thr_live_1", "turn": {"id": "turn_9"}}}]})
    r = c.post(f"/api/v1/conversations/{cid}/steer?workspace=live", json={"text": "테스트도 해줘"}, headers=H())
    assert r.status_code == 202
    st = s.take_commands()[0]
    assert st.command_type == "steer" and st.payload["steps"][0]["params"]["expectedTurnId"] == "turn_9"
    minted = s.gate.minted
    r = c.post(f"/api/v1/conversations/{cid}/interrupt?workspace=live", headers=H())
    assert r.json()["status"] == "interrupt_sent"
    it = s.take_commands()[0]
    assert it.command_type == "interrupt" and it.ticket is None and s.gate.minted == minted  # stopping is free


def test_emergency_stop(env):
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True
    _, cid = conv(c, emp, work, "치이카와", ws="live")
    c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "시작"}, headers=H())
    r = c.post("/api/v1/settings/emergency-stop?workspace=live", headers=H()).json()
    assert r["enabled"] is False and r["dropped_commands"] == 1
    assert [q.command_type for q in s.state.queue] == ["interrupt"]


# ---------------------------------------------------------------- meetings & handoffs
def test_meeting_calls_only_addressed_ais_and_never_auto_replies(env):
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True
    p = proj(c, work, "live")
    ids = [c.post("/api/v1/conversations?workspace=live", json={"project_id": p, "employee_id": emp["live"][n],
                                                                "work_folder": str(work)}).json()["id"]
           for n in ("치이카와", "하치와레", "우사기")]
    m = c.post("/api/v1/meetings?workspace=live", json={"project_id": p, "topic": "출석 개편", "participants": ids}).json()
    assert s.gate.minted == 0  # creating a meeting calls nobody
    assert c.post(f"/api/v1/meetings/{m['id']}/messages?workspace=live", json={"text": "의견?", "to": [ids[1]]}).status_code == 428
    c.post(f"/api/v1/meetings/{m['id']}/messages?workspace=live", json={"text": "의견?", "to": [ids[1]]}, headers=H())
    cmds = s.take_commands()
    assert [q.conversation_id for q in cmds] == [ids[1]] and s.gate.minted == 1
    # 하치와레 replies; nobody else is prompted automatically
    c.post("/api/v1/runner/chat-events?workspace=live", headers={"X-Runner-Token": TOKEN}, json={
        "conversation_id": ids[1], "run_id": cmds[0].run_id, "raw": [
            {"type": "system", "subtype": "init", "session_id": "cc1"},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "버튼을 하나로 합치자"}]}},
            {"type": "result", "subtype": "success", "is_error": False}]})
    assert s.state.queue == [] and s.gate.minted == 1
    reply = next(x for x in msgs(c, ids[1], "live") if x["role"] == "assistant")
    r = c.post(f"/api/v1/meetings/{m['id']}/relay?workspace=live", json={"message_id": reply["id"], "to": [ids[0], ids[2]]},
               headers=H())
    assert r.status_code == 202
    cmds = s.take_commands()
    assert sorted(q.conversation_id for q in cmds) == sorted([ids[0], ids[2]]) and s.gate.minted == 3
    tl = c.get(f"/api/v1/meetings/{m['id']}?workspace=live").json()["timeline"]
    assert any("하치와레의 답변을 전달해요" in x["text"] for x in tl)


def test_handoff_draft_is_free_and_send_is_one_call(env):
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True
    p = proj(c, work, "live")
    a = c.post("/api/v1/conversations?workspace=live", json={"project_id": p, "employee_id": emp["live"]["치이카와"], "work_folder": str(work)}).json()["id"]
    b = c.post("/api/v1/conversations?workspace=live", json={"project_id": p, "employee_id": emp["live"]["하치와레"], "work_folder": str(work)}).json()["id"]
    h = c.post("/api/v1/handoffs?workspace=live", json={"kind": "review", "from_conversation_id": a, "to_conversation_id": b,
                                                       "goal": "출석 버튼 수정 검수"}).json()
    assert "검수 요청" in h["package_text"] and "통과/수정 필요" in h["package_text"] and s.gate.minted == 0
    assert c.post(f"/api/v1/handoffs/{h['id']}/send?workspace=live", headers=H()).status_code == 202
    assert s.gate.minted == 1 and s.take_commands()[0].conversation_id == b
    assert c.post(f"/api/v1/handoffs/{h['id']}/send?workspace=live", headers=H()).status_code == 409
    hist = c.get(f"/api/v1/projects/{p}/history?workspace=live").json()
    assert len(hist["conversations"]) == 2 and hist["handoffs"][0]["status"] == "sent"


# ---------------------------------------------------------------- Crosswalk relay
def test_relay_friends(env):
    c, app, emp, work = env
    s = svc(app, "live")
    s.gate.model_calls_enabled = True
    p = proj(c, work, "live")
    body = {"project_id": p, "employee_id": emp["live"]["도라미"], "work_folder": str(work)}
    assert c.post("/api/v1/conversations?workspace=live", json=body).json()["error"]["code"] == "relay_not_configured"
    assert c.put(f"/api/v1/relay/crosswalk/targets/{emp['live']['치이카와']}?workspace=live", json={"to": "x"}).status_code == 400
    c.put(f"/api/v1/relay/crosswalk/targets/{emp['live']['도라미']}?workspace=live", json={"crosswalk": "nyang-dorami"})
    cid = c.post("/api/v1/conversations?workspace=live", json=body).json()["id"]
    r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "주간 콘텐츠 계획 정리해줘"}, headers=H())
    assert r.json()["error"]["code"] == "relay_not_connected"  # no key on this machine
    calls = []
    s.relay = CrosswalkRelay(lambda tool, b: calls.append((tool, b)) or {"text": "posted k3n9x2"})
    r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "주간 콘텐츠 계획 정리해줘"}, headers=H())
    assert r.status_code == 202 and calls[0][0] == "post" and calls[0][1]["crosswalk"] == "nyang-dorami"
    assert calls[0][1]["for"] == "도라미 (Muse)" and s.gate.minted == 1
    att = c.post("/api/v1/attachments?workspace=live", json={"filename": "a.txt", "mime": "text/plain",
                                                             "data_base64": base64.b64encode(b"x").decode()}).json()
    r = c.post(f"/api/v1/conversations/{cid}/messages?workspace=live", json={"text": "파일", "attachment_ids": [att["id"]]}, headers=H())
    assert r.json()["error"]["code"] == "relay_no_attachments"
    with pytest.raises(PermissionError):
        s.relay._call("settings", {"wake": {}})  # Studio never sets wake rules or schedules
    calls.clear()
    assert c.post(f"/api/v1/conversations/{cid}/relay/check?workspace=live").status_code == 428
    c.post(f"/api/v1/conversations/{cid}/relay/check?workspace=live", headers=H())
    assert calls[0][0] == "read" and calls[0][1]["peek"] is True and s.gate.minted == 1  # reading is free


# ---------------------------------------------------------------- gate unit
def test_gate_tickets_single_use_bound_and_expiring():
    g = ModelCallGate(model_calls_enabled=True)
    a = UserAction(kind="send", client_action_id="act-123456789", origin="user_request")
    t = g.mint(a, "start_turn", "c1", {"x": 1})
    with pytest.raises(QuotaRuleViolation):
        g.consume(t, "start_turn", "c1", {"x": 2})  # edited after the click
    with pytest.raises(QuotaRuleViolation):
        g.consume(t, "start_turn", "c2", {"x": 1})  # other conversation
    g.consume(t, "start_turn", "c1", {"x": 1})
    with pytest.raises(QuotaRuleViolation):
        g.consume(t, "start_turn", "c1", {"x": 1})  # replay
    t2 = g.mint(a, "start_turn", "c1", {"x": 1}, now=utcnow() - timedelta(minutes=10))
    with pytest.raises(QuotaRuleViolation):
        g.consume(t2, "start_turn", "c1", {"x": 1})  # expired
    with pytest.raises(QuotaRuleViolation):
        g.mint(UserAction(kind="interrupt", client_action_id="act-123456789", origin="user_request"), "start_turn", "c1", {})
    with pytest.raises(Exception):
        UserAction(kind="send", client_action_id="act-123456789", origin="scheduler")
    g.model_calls_enabled = False
    with pytest.raises(QuotaRuleViolation):
        g.mint(a, "start_turn", "c1", {})


def test_static_only_user_paths_mint_and_replies_never_send():
    root = Path(__file__).resolve().parents[1] / "nyang_studio"
    minters = set()
    for f in root.rglob("*.py"):
        src = f.read_text(encoding="utf-8")
        if ".mint(" in src:
            minters.add(f.relative_to(root).as_posix())
    assert minters == {"chat/service.py"}, minters
    tree = ast.parse((root / "chat" / "service.py").read_text(encoding="utf-8"))
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for name in ("ingest_chat_events", "_apply", "create_conversation", "create_meeting", "draft_handoff",
                 "check_relay_replies", "history", "add_attachment", "set_choice"):
        called = {n.func.attr for n in ast.walk(funcs[name]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        assert not called & {"send", "_queue", "mint", "steer", "decide_approval", "meeting_send", "_send_relay"}, name
    # nothing in the app runs on a timer
    for f in root.rglob("*.py"):
        src = f.read_text(encoding="utf-8")
        for bad in ("BackgroundTasks", "add_task(", "on_event(\"startup\"", "lifespan=", "threading.Timer", "sched."):
            assert bad not in src, (f.name, bad)
