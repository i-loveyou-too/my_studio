"""Imports, notifications, worktrees (server side) and the Pickle agent link."""
import ast
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from nyang_studio.agentlink import tokens
from nyang_studio.agentlink.server import create_agent_app
from nyang_studio.chat import importers

from test_durable_security import TOKEN, H, live_conv, make

RT = {"X-Runner-Token": TOKEN}


def take(c):
    return c.get("/api/v1/runner/commands", headers=RT).json()


# ---------------------------------------------------------------- importers (pure)
def test_codex_thread_read_shape_from_pinned_schema():
    thread = {"id": "thr_1", "name": "로그인 버그", "turns": [
        {"id": "t1", "status": "completed", "items": [
            {"type": "userMessage", "id": "u", "content": [{"type": "text", "text": "고쳐줘", "text_elements": []},
                                                           {"type": "localImage", "path": "/x.png"}]},
            {"type": "commandExecution", "id": "c", "command": "pytest -q", "status": "completed", "exitCode": 0},
            {"type": "fileChange", "id": "f", "changes": [{"path": "app.py"}], "status": "completed"},
            {"type": "reasoning", "id": "r", "summary": [], "content": []},
            {"type": "agentMessage", "id": "a", "text": "고쳤어요"}]}]}
    roles = [(m["role"], m["text"]) for m in importers.codex_thread_messages(thread)]
    assert roles == [("user", "고쳐줘\n[이미지]"), ("tool", "pytest -q"), ("artifact", "파일 변경: app.py"),
                     ("assistant", "고쳤어요")]
    rows = importers.codex_thread_rows({"data": [{"id": "thr_1", "name": "x", "updatedAt": 1798433938},
                                                 {"id": "bad id!", "name": "y"}]})
    assert [r["ref"] for r in rows] == ["thr_1"]


def test_claude_transcript_lines_skip_tool_results_and_sidechains():
    lines = [
        {"type": "user", "message": {"role": "user", "content": "테스트 고쳐줘"}, "timestamp": "2026-12-29T01:00:00Z"},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "볼게요"}, {"type": "tool_use", "name": "Bash"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": "secret output"}]}},
        {"type": "assistant", "isSidechain": True, "message": {"content": [{"type": "text", "text": "subagent"}]}},
        {"type": "summary", "summary": "x"}, "not json"]
    out = importers.claude_transcript_messages(lines)
    assert [(m["role"], m["text"]) for m in out] == [("user", "테스트 고쳐줘"), ("assistant", "볼게요"), ("tool", "Bash")]


def test_manual_chatgpt_and_claude_exports():
    gpt = [{"title": "단어장", "current_node": "c", "mapping": {
        "a": {"message": None, "parent": None},
        "b": {"parent": "a", "message": {"author": {"role": "user"}, "content": {"parts": ["영단어 퀴즈 만들어줘"]}, "create_time": 1}},
        "c": {"parent": "b", "message": {"author": {"role": "assistant"}, "content": {"parts": ["네!"]}, "create_time": 2}}}}]
    assert importers.detect_and_list("chatgpt_export", json.dumps(gpt))[0] == {"index": 0, "title": "단어장", "messages": 2, "updated_at": None}
    title, msgs = importers.manual_messages("chatgpt_export", json.dumps(gpt))
    assert title == "단어장" and [m["role"] for m in msgs] == ["user", "assistant"]
    cl = [{"name": "수학", "chat_messages": [{"sender": "human", "text": "미분 설명"}, {"sender": "assistant", "text": "좋아요"}]}]
    assert [m["text"] for m in importers.manual_messages("claude_export", json.dumps(cl))[1]] == ["미분 설명", "좋아요"]
    try:
        importers.manual_messages("claude_export", json.dumps(gpt))
        raise AssertionError
    except importers.ImportFormatError:
        pass


# ---------------------------------------------------------------- import flow through the Runner
def test_import_codex_list_then_read_makes_resumable_conversation(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    p = c.post("/api/v1/projects", json={"name": "AIMON", "roots": [str(work)]}).json()["id"]
    body = {"project_id": p, "employee_id": emp["치이카와"], "op": "list"}
    assert c.post("/api/v1/imports", json=body).status_code == 428  # must be a click
    req = c.post("/api/v1/imports", json=body, headers=H()).json()
    cmd = take(c)[0]
    assert cmd["command_type"] == "import_list" and cmd["ticket"]["signature"]
    assert cmd["payload"] == {"transport": "codex_read", "steps": [{"method": "thread/list", "params": {"limit": 50}}]}
    assert app.state.chat["live"].gate.minted == 0  # a read is not a model call, and needs no "모델 호출 켜기"
    c.post("/api/v1/runner/local-results", headers=RT, json={"command_id": cmd["id"], "ok": True, "data": {
        "result": {"data": [{"id": "thr_9", "name": "결제 오류", "updatedAt": 1798433938}]}}})
    assert c.get(f"/api/v1/imports/{req['id']}").json()["rows"][0]["ref"] == "thr_9"
    req2 = c.post("/api/v1/imports", json={**body, "op": "read", "source_ref": "thr_9"}, headers=H()).json()
    cmd2 = take(c)[0]
    assert cmd2["payload"]["steps"][0] == {"method": "thread/read", "params": {"threadId": "thr_9", "includeTurns": True}}
    c.post("/api/v1/runner/local-results", headers=RT, json={"command_id": cmd2["id"], "ok": True, "data": {"result": {
        "thread": {"id": "thr_9", "name": "결제 오류", "turns": [{"id": "t", "status": "completed", "items": [
            {"type": "userMessage", "id": "u", "content": [{"type": "text", "text": "결제가 안 돼"}]},
            {"type": "agentMessage", "id": "a", "text": "원인을 찾았어요"}]}]}}}})
    done = c.get(f"/api/v1/imports/{req2['id']}").json()
    conv = [x for x in c.get("/api/v1/conversations").json() if x["id"] == done["conversation_id"]][0]
    assert conv["mode"] == "resume" and conv["provider_session_ref"] == "thr_9"
    texts = [m["text"] for m in c.get(f"/api/v1/conversations/{conv['id']}/messages").json()]
    assert texts[1:] == ["결제가 안 돼", "원인을 찾았어요"]


def test_import_refusals_are_honest(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    p = c.post("/api/v1/projects", json={"name": "A", "roots": [str(work)]}).json()["id"]
    r = c.post("/api/v1/imports", json={"project_id": p, "employee_id": emp["우사기"], "op": "read", "source_ref": "x"}, headers=H())
    assert r.json()["error"]["code"] == "import_unsupported"
    r = c.post("/api/v1/imports", json={"project_id": p, "employee_id": emp["모몽가"], "op": "list"}, headers=H())
    assert r.json()["error"]["code"] == "import_manual_only"
    r = c.post("/api/v1/imports", json={"project_id": p, "employee_id": emp["하치와레"], "op": "read",
                                        "source_ref": "../../etc/passwd"}, headers=H())
    assert r.json()["error"]["code"] == "bad_ref"
    # manual import works for any friend, incl. Pickle
    conv = c.post("/api/v1/imports/manual", headers=H(), json={"project_id": p, "employee_id": emp["모몽가"],
                                                                "format": "text", "content": "피클이 정리한 일정\n월: 수업"}).json()
    assert conv["mode"] == "imported"


# ---------------------------------------------------------------- notifications
def test_notifications_for_done_and_approval_without_content_by_default(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    _, cid = live_conv(c, emp, work)
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    run = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "학생 성적표 정리"}, headers=H()).json()["run_id"]
    c.post("/api/v1/runner/chat-events", headers=RT, json={"conversation_id": cid, "run_id": run, "raw": [
        {"method": "turn/started", "params": {"turn": {"id": "t1"}}},
        {"id": 7, "method": "item/commandExecution/requestApproval",
         "params": {"threadId": "x", "turnId": "t1", "itemId": "i", "command": "rm -rf build", "reason": "정리"}},
        {"method": "item/agentMessage/delta", "params": {"delta": "김민지 92점", "itemId": "a"}},
        {"method": "turn/completed", "params": {"turn": {"id": "t1", "status": "completed"}}}]})
    ns = c.get("/api/v1/runner/notifications?after_seq=0", headers=RT).json()
    assert [n["kind"] for n in ns] == ["approval", "done"]
    assert all("김민지" not in n["body"] for n in ns)  # no content on the lock screen unless the user turns preview on
    assert c.post("/api/v1/notifications/read", json={"up_to_seq": 2}).json()["marked"] == 2
    assert c.get("/api/v1/notifications?unread=true").json() == []


# ---------------------------------------------------------------- worktrees (server side)
def test_worktree_flow_server_side(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    p, cid = live_conv(c, emp, work)
    wt = c.post(f"/api/v1/conversations/{cid}/worktree", headers=H()).json()
    cmd = take(c)[0]
    assert cmd["command_type"] == "worktree_add" and cmd["payload"]["branch"] == f"nyang/{cid.replace('-', '')[:8]}"
    path = str(tmp_path / "wt" / cid.replace("-", "")[:8])
    c.post("/api/v1/runner/local-results", headers=RT, json={"command_id": cmd["id"], "ok": True,
                                                             "data": {"op": "worktree_add", "path": path, "base_sha": "a" * 40}})
    conv = [x for x in c.get("/api/v1/conversations").json() if x["id"] == cid][0]
    assert conv["work_folder"] == path
    c.post(f"/api/v1/worktrees/{wt['id']}/remove", headers=H())
    cmd = take(c)[0]
    c.post("/api/v1/runner/local-results", headers=RT, json={"command_id": cmd["id"], "ok": True, "data": {"op": "worktree_remove"}})
    conv = [x for x in c.get("/api/v1/conversations").json() if x["id"] == cid][0]
    assert conv["work_folder"] == str(work.resolve())
    last = c.get(f"/api/v1/conversations/{cid}/messages").json()[-1]
    assert "merge --no-ff" in last["data"]["merge_hint"]  # merging stays the user's own step


# ---------------------------------------------------------------- agent link (Pickle)
def _link(tmp_path):
    c, app, emp = make(tmp_path)
    work = tmp_path / "w"; work.mkdir()
    p = c.post("/api/v1/projects", json={"name": "A", "roots": [str(work)]}).json()["id"]
    svc = app.state.chat["live"]
    from nyang_studio.chat.crosswalk import CrosswalkTarget  # noqa: F401  (Pickle needs no Crosswalk here)
    conv = svc._make_imported(__import__("uuid").UUID(p), __import__("uuid").UUID(emp["모몽가"]), str(work.resolve()),
                              "피클", [], {"kind": "test"}, None)
    svc._flush()
    agent = TestClient(create_agent_app(app.state.live_db, "studio.example.ts.net"), base_url="https://studio.example.ts.net")
    return c, app, emp, str(conv.id), agent


def test_agent_link_is_off_by_default_and_needs_a_scoped_key(tmp_path):
    c, app, emp, cid, agent = _link(tmp_path)
    assert agent.post("/agent/v1/tools/list_tasks", json={}).status_code == 503  # off
    assert agent.get("/agent/v1/guide").status_code == 200  # guide text has no secrets
    r = c.post(f"/api/v1/conversations/{cid}/agent-tasks", json={"text": "다음 주 일정 정리"}, headers=H())
    assert r.json()["error"]["code"] == "agent_link_off"
    c.patch("/api/v1/settings", json={"agent_link_enabled": True}, headers=H())
    assert c.post(f"/api/v1/conversations/{cid}/agent-tasks", json={"text": "x"}, headers=H()).json()["error"]["code"] == "agent_link_no_token"
    assert agent.post("/agent/v1/tools/list_tasks", json={}).status_code == 401
    assert c.post("/api/v1/agent-link/tokens", json={"employee_id": emp["치이카와"]}, headers=H()).status_code == 400


def test_agent_link_rest_and_mcp_round_trip(tmp_path):
    c, app, emp, cid, agent = _link(tmp_path)
    c.patch("/api/v1/settings", json={"agent_link_enabled": True}, headers=H())
    tok = c.post("/api/v1/agent-link/tokens", json={"employee_id": emp["모몽가"]}, headers=H()).json()
    assert tok["token"].startswith("nyl_")
    assert all("token" not in t for t in c.get("/api/v1/agent-link/tokens").json())  # shown once only
    out = c.post(f"/api/v1/conversations/{cid}/agent-tasks", json={"text": "다음 주 일정 정리해줘"}, headers=H()).json()
    task = out["agent_task_id"]
    auth = {"Authorization": f"Bearer {tok['token']}"}
    # REST door
    assert agent.post("/agent/v1/tools/list_tasks", json={}, headers=auth).json()["tasks"][0]["task_id"] == task
    assert agent.post("/agent/v1/tools/get_task", json={"task_id": task}, headers=auth).json()["body"] == "다음 주 일정 정리해줘"
    # MCP door (Streamable HTTP, JSON responses)
    init = agent.post("/mcp", headers=auth, json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                                   "params": {"protocolVersion": "2025-06-18", "capabilities": {}}}).json()
    assert init["result"]["capabilities"]["tools"] is not None
    assert agent.post("/mcp", headers=auth, json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code == 202
    names = [t["name"] for t in agent.post("/mcp", headers=auth, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}).json()["result"]["tools"]]
    assert names == ["list_tasks", "get_task", "report_status", "submit_result"]
    st = agent.post("/mcp", headers=auth, json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
        "name": "report_status", "arguments": {"task_id": task, "status": "working", "note": "캘린더 보는 중"}}}).json()
    assert st["result"]["isError"] is False
    agent.post("/agent/v1/tools/submit_result", headers=auth, json={"task_id": task, "text": "월 수업, 수 과외\x07"})
    msgs = c.get(f"/api/v1/conversations/{cid}/messages").json()
    assert msgs[-1]["role"] == "assistant" and msgs[-1]["text"] == "월 수업, 수 과외"  # control chars stripped
    assert any(m["role"] == "progress" and "working" in m["text"] for m in msgs)
    assert c.get(f"/api/v1/conversations/{cid}/agent-tasks").json()[0]["status"] == "done"
    assert agent.post("/agent/v1/tools/submit_result", headers=auth, json={"task_id": task, "text": "again"}).status_code == 409
    assert app.state.chat["live"].gate.minted == 0  # Studio called no model for any of this


def test_agent_link_scope_revoke_and_host(tmp_path):
    c, app, emp, cid, agent = _link(tmp_path)
    c.patch("/api/v1/settings", json={"agent_link_enabled": True}, headers=H())
    pickle = c.post("/api/v1/agent-link/tokens", json={"employee_id": emp["모몽가"]}, headers=H()).json()
    muse = c.post("/api/v1/agent-link/tokens", json={"employee_id": emp["도라미"]}, headers=H()).json()
    task = c.post(f"/api/v1/conversations/{cid}/agent-tasks", json={"text": "비밀 일"}, headers=H()).json()["agent_task_id"]
    other = {"Authorization": f"Bearer {muse['token']}"}
    assert agent.post("/agent/v1/tools/list_tasks", json={}, headers=other).json()["tasks"] == []
    assert agent.post("/agent/v1/tools/get_task", json={"task_id": task}, headers=other).status_code == 404
    evil = TestClient(create_agent_app(app.state.live_db, "studio.example.ts.net"), base_url="https://evil.example")
    assert evil.post("/agent/v1/tools/list_tasks", json={}, headers={"Authorization": f"Bearer {pickle['token']}"}).status_code == 421
    assert c.delete(f"/api/v1/agent-link/tokens/{pickle['ref']}", headers=H()).json()["revoked"] == pickle["ref"]
    assert agent.post("/agent/v1/tools/list_tasks", json={}, headers={"Authorization": f"Bearer {pickle['token']}"}).status_code == 401
    assert agent.options("/mcp").status_code == 405  # no CORS


def test_static_agent_link_and_new_paths_never_call_models():
    root = Path(__file__).resolve().parents[1] / "nyang_studio"
    for f in (root / "agentlink").glob("*.py"):
        src = f.read_text(encoding="utf-8")
        for bad in ("subprocess", "urllib.request", "httpx", "requests", "anthropic", "openai", ".mint(", "Timer"):
            assert bad not in src, (f.name, bad)
    tree = ast.parse((root / "chat" / "service.py").read_text(encoding="utf-8"))
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for name in ("sync_agent_link", "ingest_local_result", "_import_result", "_worktree_result", "_notify",
                 "import_manual", "_make_imported", "_load", "list_notifications", "agent_link_send"):
        called = {n.func.attr for n in ast.walk(funcs[name]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
        assert not called & {"send", "_queue", "mint", "steer", "decide_approval", "meeting_send", "_send_relay"}, name


def test_pickle_conversation_needs_no_crosswalk_and_messages_wait_for_pickle(tmp_path):
    c, app, emp = make(tmp_path)
    work = tmp_path / "w"; work.mkdir()
    _, cid = live_conv(c, emp, work, who="모몽가")   # used to fail with relay_not_configured
    assert cid and len(cid) == 36
    c.patch("/api/v1/settings", json={"agent_link_enabled": True}, headers=H())
    c.post("/api/v1/agent-link/tokens", json={"employee_id": emp["모몽가"]}, headers=H())
    out = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "다음 주 과외 일정 정리해줘"}, headers=H()).json()
    assert out["agent_task_id"] and "피클 앱" in out["notice"]
    assert c.get(f"/api/v1/conversations/{cid}/agent-tasks").json()[0]["status"] == "waiting"
    assert app.state.chat["live"].gate.minted == 0      # nothing ran; Pickle picks it up when she asks Pickle
    assert take(c) == [] or all(x.get("kind") != "start_turn" for x in take(c))
    # Muse and 요밍 still need their Crosswalk target first
    for who in ("도라미", "여우"):
        if who in emp:
            r = c.post("/api/v1/conversations", json={"project_id": c.get("/api/v1/projects").json()[0]["id"],
                                                      "employee_id": emp[who], "work_folder": str(work)})
            assert r.json()["error"]["code"] == "relay_not_configured"
