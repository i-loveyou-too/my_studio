from fastapi.testclient import TestClient

from nyang_studio.api.app import create_app
from nyang_studio.demo import load_fixture, seed_demo
from nyang_studio.store import Store

TOKEN = "test-runner-token-0123456789"


def client():
    st = Store()
    seed_demo(st)
    return TestClient(create_app(st, runner_token=TOKEN)), st


def test_live_workspace_starts_honest_and_empty():
    c, _ = client()
    snap = c.get("/api/v1/workspace/snapshot").json()
    assert snap["origin"] == "live" and snap["sessions"] == []
    by = {v["provider"]: v for v in snap["quotas"]}
    assert by["codex"]["status"] == "unavailable" and by["codex"]["windows"] == []
    assert by["muse"]["status"] == "manual"
    assert len(snap["employees"]) == 8  # 7 friends + 머랭
    labels = {p["descriptor"]["kind"]: p["honest_label"] for p in c.get("/api/v1/providers").json()}
    assert labels["chatgpt_dots"] == "외부 서비스 · 자동 상태 조회 미지원"
    assert labels["codex"] == "내 Mac에서 확인됨: OBSERVE, QUOTA"
    assert labels["claude_code"] == "내 Mac에서 확인됨: OBSERVE"
    assert labels["antigravity"] == "내 Mac에서 확인됨: QUOTA"


def test_demo_workspace_is_all_fixture():
    c, _ = client()
    snap = c.get("/api/v1/workspace/snapshot", params={"workspace": "demo"}).json()
    assert snap["origin"] == "fixture"
    assert snap["sessions"] and all(s["origin"] == "fixture" for s in snap["sessions"])
    states = {s["provider_session_ref"]: s["state"] for s in snap["sessions"]}
    assert states["thr_real_01"] == "IDLE"  # pinned Codex sequence ends idle, its approval resolved
    assert states["cc_demo_a"] == "WAITING_APPROVAL"
    assert states["agy_sess_1"] == "WAITING_APPROVAL"
    assert states["manual:햄토리"] == "MANUAL"
    manual = [s for s in snap["sessions"] if s["state"] == "MANUAL"]
    assert all(s["overlay"] == "NOT_APPLICABLE" and s["last_user_sync_at"] for s in manual)
    assert snap["approvals_pending"] == 2  # Claude + Antigravity; the Codex one was resolved
    names = {e["display_name"]: e for e in snap["employees"]}
    assert names["도라미"]["session_count"] == 1 and names["햄토리"]["session_count"] == 1


def test_fixture_cannot_enter_live_and_live_needs_token():
    c, _ = client()
    raw = load_fixture("codex/rate_limits.json")["raw"]
    r = c.post("/api/v1/runner/ingest", json={"provider": "codex", "origin": "fixture", "raw": raw},
               headers={"X-Runner-Token": TOKEN})
    assert r.status_code == 422 and r.json()["error"]["code"] == "origin_workspace_mismatch"
    r = c.post("/api/v1/runner/ingest", json={"provider": "codex", "origin": "live", "raw": raw})
    assert r.status_code == 401 and set(r.json()["error"]) == {"code", "message", "trace_id", "retryable"}
    r = c.post("/api/v1/runner/ingest", json={"provider": "codex", "origin": "live", "raw": raw,
                                               "runner_stream": "mac1/codex", "runner_seq": 1},
               headers={"X-Runner-Token": TOKEN})
    assert r.status_code == 200 and r.json()["quotas"] == 2
    # replayed batch from the runner spool is ignored
    r = c.post("/api/v1/runner/ingest", json={"provider": "codex", "origin": "live", "raw": raw,
                                               "runner_stream": "mac1/codex", "runner_seq": 1},
               headers={"X-Runner-Token": TOKEN})
    assert r.json()["replayed_batch"] is True
    by = {v["provider"]: v for v in c.get("/api/v1/quotas/current").json()}
    assert by["codex"]["status"] == "ok" and len(by["codex"]["windows"]) == 2


def test_probe_returns_plan_only():
    c, _ = client()
    r = c.post("/api/v1/connections/probe", json={"provider": "antigravity"}).json()
    assert r["status"] == "needs_runner"
    assert ["agy", "usage", "--json"] in [s["argv"] for s in r["steps"]]


def test_manual_endpoints():
    c, _ = client()
    r = c.post("/api/v1/manual/chatgpt_dots/brief", json={"provider": "chatgpt_dots", "employee_name": "여우",
              "goal": "장학금 공고 정리", "deliverable_format": "표"})
    assert r.status_code == 200 and "여우" in r.json()["text"]
    assert c.post("/api/v1/manual/codex/brief", json={"provider": "codex", "employee_name": "x", "goal": "g",
                  "deliverable_format": "f"}).status_code == 400
    r = c.post("/api/v1/manual/muse/status", json={"employee_ref": "도라미", "status": "in_progress_reported"})
    assert r.status_code == 200
    assert c.post("/api/v1/manual/muse/status", json={"employee_ref": "도라미", "status": "??"}).status_code == 422
    assert c.post("/api/v1/artifacts/import", json={"provider": "muse", "kind": "link", "title": "t",
                  "content_uri": "http://x"}).status_code == 422


def test_budget_endpoints():
    c, _ = client()
    s = c.get("/api/v1/costs/summary").json()
    assert s["hard_cap_krw"] == 50_000 and s["auto_switch_to_api"] is False
    r = c.post("/api/v1/budget/reservations", json={"key": "task-1-run-1", "billing_mode": "api_metered",
                                                     "estimated_max_krw": 1000})
    assert r.status_code == 409 and r.json()["error"]["code"] == "api_auto_switch_off_needs_user_confirmation"
    assert c.patch("/api/v1/budget-policy", json={"monthly_target_krw": 70_000}).status_code == 422


def test_events_poll_and_sse():
    c, _ = client()
    r = c.get("/api/v1/events", params={"workspace": "demo", "cursor": 0, "limit": 5}).json()
    assert len(r["events"]) == 5 and r["next_cursor"] == 5
    with c.stream("GET", "/api/v1/events/stream", params={"workspace": "demo", "cursor": 3, "once": True}) as s:
        body = "".join(s.iter_text())
    assert "id: 4\n" in body and "event: snapshot-hint" in body


def test_openapi_exposes_contract():
    c, _ = client()
    paths = c.get("/api/v1/openapi.json").json()["paths"]
    for p in ("/api/v1/workspace/snapshot", "/api/v1/quotas/current", "/api/v1/events/stream", "/api/v1/runner/ingest"):
        assert p in paths
