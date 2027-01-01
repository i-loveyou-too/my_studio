"""C5 storage + forged-instruction hardening."""
import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from nyang_studio.api.app import create_app
from nyang_studio.api.security import new_pairing_code
from nyang_studio.chat.storage import LATEST, MIGRATIONS, ChatDB, restore
from nyang_studio.store import Store

TOKEN = "runner-token-for-tests-0123456789"


def H():
    return {"X-Nyang-User-Action": "act-" + uuid4().hex[:12]}


def make(tmp_path, pair=True):
    st = Store()
    app = create_app(st, runner_token=TOKEN, data_dir=str(tmp_path / "data"))
    c = TestClient(app)
    if pair:
        r = c.post("/api/v1/auth/pair", json={"code": new_pairing_code(app.state.live_db)})
        assert r.status_code == 200
        c.headers["X-Nyang-CSRF"] = r.json()["csrf"]
    emp = {e.display_name: str(e.id) for e in st.ws("live").employees.values()}
    return c, app, emp


def live_conv(c, emp, work, who="치이카와"):
    p = c.post("/api/v1/projects", json={"name": "AIMON", "roots": [str(work)]}).json()["id"]
    cid = c.post("/api/v1/conversations", json={"project_id": p, "employee_id": emp[who], "work_folder": str(work)}).json()["id"]
    return p, cid


# ---------------------------------------------------------------- storage
def test_migrations_apply_in_order_and_upgrade_old_file(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    for stmt in [s for s in MIGRATIONS[0][1].split(";") if s.strip()]:
        conn.execute(stmt)
    conn.execute("PRAGMA user_version=1")
    conn.commit()
    conn.close()
    db = ChatDB(path)
    assert db.version == LATEST
    assert db.conn.execute("SELECT name FROM sqlite_master WHERE name='agent_tasks'").fetchone()
    assert oct(path.stat().st_mode & 0o777) in ("0o600", "0o644")  # existing file keeps its mode
    assert ChatDB(tmp_path / "new.db").path.stat().st_mode & 0o077 == 0  # new file: owner only


def test_history_survives_restart_and_backup_restore(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    p, cid = live_conv(c, emp, work)
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "로그인 버그 고쳐줘"}, headers=H())
    assert r.status_code == 202
    run_id = r.json()["run_id"]
    c.post("/api/v1/runner/chat-events", headers={"X-Runner-Token": TOKEN}, json={
        "conversation_id": cid, "run_id": run_id,
        "raw": [{"method": "turn/started", "params": {"turn": {"id": "t1"}}},
                {"method": "item/agentMessage/delta", "params": {"delta": "고쳤어요", "itemId": "i1"}},
                {"method": "turn/completed", "params": {"turn": {"id": "t1", "status": "completed"}}}]})
    backup = c.post("/api/v1/settings/backup", headers=H()).json()["file"]
    # restart: a new app on the same folder sees the same history and settings
    c2, app2, _ = make(tmp_path)
    texts = [m["text"] for m in c2.get(f"/api/v1/conversations/{cid}/messages").json()]
    assert "로그인 버그 고쳐줘" in texts and any("고쳤어요" in t for t in texts)
    assert c2.get("/api/v1/settings/model-calls").json()["enabled"] is True
    assert c2.get("/api/v1/notifications").json()[0]["kind"] == "done"
    # restore the backup offline
    db_path = tmp_path / "data" / "live" / "nyang.db"
    out = restore(db_path, db_path.parent / "backups" / backup)
    assert out == db_path and db_path.with_suffix(".before-restore").exists()


def test_restart_marks_inflight_runs_interrupted_without_calling_anything(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    _, cid = live_conv(c, emp, work)
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "일해줘"}, headers=H())
    c2, app2, _ = make(tmp_path)
    conv = [x for x in c2.get("/api/v1/conversations").json() if x["id"] == cid][0]
    assert conv["status"] == "interrupted"
    assert app2.state.chat["live"].gate.minted == 0  # nothing new was issued on restart


def test_ticket_ids_stay_used_across_restart(tmp_path):
    db = ChatDB(tmp_path / "t.db")
    assert db.mark_ticket_used("abc") is True
    assert ChatDB(tmp_path / "t.db").mark_ticket_used("abc") is False


def test_delete_and_export(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    p, cid = live_conv(c, emp, work)
    assert c.get(f"/api/v1/projects/{p}/export").json()["format"] == "nyang-studio-export/1"
    assert c.delete(f"/api/v1/conversations/{cid}").status_code == 428  # needs a click
    assert c.delete(f"/api/v1/conversations/{cid}", headers=H()).json()["deleted"] == cid
    c2, _, _ = make(tmp_path)
    assert all(x["id"] != cid for x in c2.get("/api/v1/conversations").json())


# ---------------------------------------------------------------- forged instructions
def test_live_needs_pairing_and_csrf(tmp_path):
    c, app, emp = make(tmp_path, pair=False)
    assert c.get("/api/v1/conversations").status_code == 401
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H()).status_code == 401
    assert c.get("/api/v1/conversations?workspace=demo").status_code == 200  # demo never spends anything
    assert c.post("/api/v1/auth/pair", json={"code": "WRONGCODE"}).status_code == 401
    r = c.post("/api/v1/auth/pair", json={"code": new_pairing_code(app.state.live_db)})
    csrf = r.json()["csrf"]
    assert c.get("/api/v1/conversations").status_code == 200
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H()).status_code == 403  # no CSRF
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True},
                   headers={**H(), "X-Nyang-CSRF": "guess"}).status_code == 403
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True},
                   headers={**H(), "X-Nyang-CSRF": csrf}).status_code == 200


def test_pairing_code_is_single_use_and_guessing_burns_it(tmp_path):
    c, app, _ = make(tmp_path, pair=False)
    code = new_pairing_code(app.state.live_db)
    assert c.post("/api/v1/auth/pair", json={"code": code}).status_code == 200
    assert TestClient(app).post("/api/v1/auth/pair", json={"code": code}).status_code == 401
    code2 = new_pairing_code(app.state.live_db)
    for _ in range(5):
        TestClient(app).post("/api/v1/auth/pair", json={"code": "AAAAAAAA"})
    assert TestClient(app).post("/api/v1/auth/pair", json={"code": code2}).status_code == 401


def test_cross_site_and_dns_rebinding_refused(tmp_path):
    c, app, emp = make(tmp_path)
    evil = {"Origin": "https://evil.example"}
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers={**H(), **evil}).status_code == 403
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True},
                   headers={**H(), "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.get("/api/v1/health", headers={"Host": "evil.example:8787"}).status_code == 421
    ok = c.patch("/api/v1/settings/model-calls", json={"enabled": False},
                 headers={**H(), "Origin": "http://127.0.0.1:8787", "Host": "127.0.0.1:8787"})
    assert ok.status_code == 200


def test_action_id_cannot_be_reused_for_another_request_and_retry_makes_no_new_call(tmp_path):
    work = tmp_path / "w"; work.mkdir()
    c, app, emp = make(tmp_path)
    _, cid = live_conv(c, emp, work)
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    h = H()
    a = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "하나"}, headers=h)
    again = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "하나"}, headers=h)
    assert a.status_code == again.status_code == 202 and a.json()["run_id"] == again.json()["run_id"]
    assert app.state.chat["live"].gate.minted == 1
    forged = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "다른 일"}, headers=h)
    assert forged.status_code == 409 and forged.json()["error"]["code"] == "action_id_reused"
    assert c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "x"},
                  headers={"X-Nyang-User-Action": "bad id with spaces"}).status_code == 400


def test_runaway_clicks_are_capped(tmp_path):
    c, app, emp = make(tmp_path)
    app.state.security.max_model_actions = 3
    work = tmp_path / "w"; work.mkdir()
    _, cid = live_conv(c, emp, work)
    codes = [c.post(f"/api/v1/conversations/{cid}/steer", json={"text": "x"}, headers=H()).status_code for _ in range(5)]
    assert codes[-1] == 429 and codes.count(429) == 2


def test_runner_routes_need_token_not_session(tmp_path):
    c, app, _ = make(tmp_path, pair=False)
    assert c.get("/api/v1/runner/commands").status_code == 401
    assert c.get("/api/v1/runner/commands", headers={"X-Runner-Token": TOKEN}).status_code == 200
    assert c.get("/api/v1/runner/notifications", headers={"X-Runner-Token": "nope"}).status_code == 401
