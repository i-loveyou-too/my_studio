"""Server setup: PostgreSQL, password sign-in, HTTPS-only host, encrypted secrets, remote Runner.
Runs only when NYANG_TEST_PG_URL points at a throwaway PostgreSQL (it wipes the public schema)."""
import base64
import os
import secrets as pysecrets
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

PG = os.environ.get("NYANG_TEST_PG_URL")
pytestmark = pytest.mark.skipif(not PG, reason="set NYANG_TEST_PG_URL to a throwaway PostgreSQL")
HOST = "studio.example.com"
TOKEN = "runner-token-for-tests-0123456789"


def H():
    return {"X-Nyang-User-Action": "act-" + uuid4().hex[:12]}


@pytest.fixture
def pg(tmp_path, monkeypatch):
    import psycopg
    with psycopg.connect(PG, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE")
        c.execute("CREATE SCHEMA public")
    key = base64.urlsafe_b64encode(pysecrets.token_bytes(32)).decode()
    monkeypatch.setenv("NYANG_MASTER_KEY", key)
    monkeypatch.setenv("NYANG_BACKUP_DIR", str(tmp_path / "backups"))
    return tmp_path, key


def server(tmp_path):
    from nyang_studio.api.app import create_app
    from nyang_studio.store import Store
    st = Store()
    app = create_app(st, runner_token=TOKEN, data_dir=str(tmp_path / "data"), database_url=PG, public_host=HOST)
    c = TestClient(app, base_url=f"https://{HOST}")
    emp = {e.display_name: str(e.id) for e in st.ws("live").employees.values()}
    return c, app, emp


def login(c, app, pw="correct horse battery"):
    from nyang_studio.api.security import set_password
    set_password(app.state.live_db, pw)
    r = c.post("/api/v1/auth/login", json={"password": pw, "label": "phone"})
    assert r.status_code == 200, r.text
    assert "secure" in r.headers["set-cookie"].lower() and "httponly" in r.headers["set-cookie"].lower()
    c.headers["X-Nyang-CSRF"] = r.json()["csrf"]


def test_pg_storage_and_restart(pg):
    tmp_path, _ = pg
    c, app, emp = server(tmp_path)
    assert app.state.live_db.kind == "postgres"
    login(c, app)
    p = c.post("/api/v1/projects", json={"name": "A", "roots": ["/Users/demo/code"]}).json()["id"]
    cid = c.post("/api/v1/conversations", json={"project_id": p, "employee_id": emp["치이카와"],
                                                "work_folder": "/Users/demo/code"}).json()["id"]
    c.patch("/api/v1/settings/model-calls", json={"enabled": True}, headers=H())
    r = c.post(f"/api/v1/conversations/{cid}/messages", json={"text": "로그인 버그"}, headers=H())
    assert r.status_code == 202
    cmd = c.get("/api/v1/runner/commands", headers={"X-Runner-Token": TOKEN}).json()[0]
    assert cmd["payload"]["steps"][0]["params"]["cwd"] == "/Users/demo/code"
    c2, app2, _ = server(tmp_path)
    login(c2, app2)
    assert [m["text"] for m in c2.get(f"/api/v1/conversations/{cid}/messages").json()][0] == "로그인 버그"
    assert app2.state.live_db.mark_ticket_used(cmd["ticket"]["id"]) is False  # used ids survive
    assert c2.get("/api/v1/settings").json()["database"] == "postgres"


def test_password_login_limits_and_host(pg):
    tmp_path, _ = pg
    c, app, emp = server(tmp_path)
    assert c.get("/api/v1/conversations").status_code == 401
    assert c.post("/api/v1/auth/login", json={"password": "x"}).json()["error"]["code"] == "password_not_set"
    from nyang_studio.api.security import set_password
    set_password(app.state.live_db, "correct horse battery")
    codes = [c.post("/api/v1/auth/login", json={"password": "wrong"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    other = TestClient(app, base_url="https://evil.example")
    assert other.get("/api/v1/health").status_code == 421
    assert c.patch("/api/v1/settings/model-calls", json={"enabled": True},
                   headers={**H(), "Origin": "https://evil.example"}).status_code == 403


def test_secrets_are_encrypted_and_master_key_is_required(pg, monkeypatch):
    tmp_path, key = pg
    c, app, emp = server(tmp_path)
    login(c, app)
    plain = "cwa_test_secret_value_123456"
    assert c.put("/api/v1/settings/secrets/crosswalk_key", json={"value": plain}).status_code == 428
    assert c.put("/api/v1/settings/secrets/crosswalk_key", json={"value": plain}, headers=H()).json()["set"] is True
    raw = app.state.live_db.kv_get("secret:crosswalk_key")
    assert plain not in raw and plain not in str(app.state.live_db.rows("crosswalk_targets"))
    assert c.get("/api/v1/settings").json()["crosswalk_key_set"] is True
    assert plain not in c.get("/api/v1/settings").text
    monkeypatch.setenv("NYANG_MASTER_KEY", base64.urlsafe_b64encode(pysecrets.token_bytes(32)).decode())
    from nyang_studio.chat.secrets_store import MasterKeyMissing
    with pytest.raises(MasterKeyMissing):
        server(tmp_path)  # another key can't open this database's secrets
    monkeypatch.delenv("NYANG_MASTER_KEY")
    with pytest.raises(MasterKeyMissing):
        server(tmp_path)  # a server never starts with secrets in the clear


def test_runner_downloads_attachment_by_sha_only(pg):
    tmp_path, _ = pg
    c, app, emp = server(tmp_path)
    login(c, app)
    a = c.post("/api/v1/attachments", json={"filename": "a.png", "mime": "image/png",
                                            "data_base64": base64.b64encode(b"\x89PNG fake").decode()}).json()
    rt = {"X-Runner-Token": TOKEN}
    assert c.get(f"/api/v1/runner/attachments/{a['sha256']}", headers=rt).content == b"\x89PNG fake"
    assert c.get(f"/api/v1/runner/attachments/{a['sha256']}").status_code == 401
    assert c.get("/api/v1/runner/attachments/..%2f..%2fetc", headers=rt).status_code in (400, 404)


def test_agent_link_on_postgres(pg):
    tmp_path, _ = pg
    c, app, emp = server(tmp_path)
    login(c, app)
    from nyang_studio.agentlink.server import create_agent_app
    import uuid
    svc = app.state.chat["live"]
    p = c.post("/api/v1/projects", json={"name": "A", "roots": ["/Users/demo"]}).json()["id"]
    conv = svc._make_imported(uuid.UUID(p), uuid.UUID(emp["모몽가"]), "/Users/demo", "피클", [], {"kind": "t"}, None)
    svc._flush()
    c.patch("/api/v1/settings", json={"agent_link_enabled": True}, headers=H())
    tok = c.post("/api/v1/agent-link/tokens", json={"employee_id": emp["모몽가"]}, headers=H()).json()["token"]
    task = c.post(f"/api/v1/conversations/{conv.id}/agent-tasks", json={"text": "일정 정리"}, headers=H()).json()["agent_task_id"]
    agent = TestClient(create_agent_app(app.state.live_db, HOST), base_url=f"https://{HOST}")
    auth = {"Authorization": f"Bearer {tok}"}
    assert agent.post("/agent/v1/tools/list_tasks", json={}, headers=auth).json()["tasks"][0]["task_id"] == task
    agent.post("/agent/v1/tools/submit_result", json={"task_id": task, "text": "끝"}, headers=auth)
    assert c.get(f"/api/v1/conversations/{conv.id}/messages").json()[-1]["text"] == "끝"


def test_pg_backup_with_pg_dump(pg):
    import shutil
    if not shutil.which("pg_dump"):
        pytest.skip("pg_dump not installed")
    tmp_path, _ = pg
    c, app, emp = server(tmp_path)
    login(c, app)
    out = c.post("/api/v1/settings/backup", headers=H()).json()["file"]
    assert out.endswith(".dump") and (tmp_path / "backups" / out).stat().st_size > 0
