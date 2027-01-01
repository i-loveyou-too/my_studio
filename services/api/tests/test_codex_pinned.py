"""Codex adapter against shapes pinned on the user's Mac (codex-cli 0.174.0-alpha.17)."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from nyang_studio.adapters import ADAPTERS
from nyang_studio.adapters.base import NormalizeContext
from nyang_studio.api.app import create_app
from nyang_studio.demo import load_fixture, seed_codex_real_shape
from nyang_studio.domain.models import DataOrigin, EventType as E, ProviderKind as P, Quality
from nyang_studio.domain.state_machine import SessionStateMachine
from nyang_studio.store import Store

NOW = datetime(2026, 12, 29, 6, 0, tzinfo=timezone.utc)
ctx = lambda: NormalizeContext(provider_account_id=uuid4(), observed_at=NOW, origin=DataOrigin.FIXTURE)  # noqa: E731


def test_real_rate_limits_shape():
    r = ADAPTERS[P.CODEX].normalize(load_fixture("codex/rate_limits_v0174_real.json")["raw"], ctx())
    by = {q.bucket_id: q for q in r.quotas}
    assert len(r.quotas) == 2  # rateLimitsByLimitId wins; the mirrored rateLimits is not counted twice
    assert by["primary"].window_minutes == 300 and by["primary"].remaining_pct == 62
    assert by["secondary"].window_minutes == 10080 and by["secondary"].remaining_pct == 94
    assert all(q.quality == Quality.VERIFIED and q.model_group == "codex" for q in r.quotas)
    assert all(q.limit_reached is None for q in r.quotas)
    assert r.account_meta == {"plan_label": "plus", "billing_mode": "subscription", "auth_mode": "subscription_login"}
    assert "accountId" not in json.dumps(r.account_meta)


def test_limit_reached_flag():
    raw = load_fixture("codex/rate_limits_v0174_real.json")["raw"]
    raw["result"]["rateLimitsByLimitId"]["codex"]["rateLimitReachedType"] = "rate_limit_reached"
    r = ADAPTERS[P.CODEX].normalize(raw, ctx())
    assert all(q.limit_reached is True for q in r.quotas)


def test_real_thread_list_keeps_only_safe_fields():
    r = ADAPTERS[P.CODEX].normalize(load_fixture("codex/thread_list_v0174_real.json")["raw"], ctx())
    assert sorted(r.sessions_seen) == [f"thr_real_{i:02d}" for i in range(1, 6)]
    meta = r.sessions_seen["thr_real_01"]
    assert meta["source_kind"] == "vscode" and meta["model_id"] == "gpt-6.2-sol"
    assert meta["last_activity_at"].tzinfo is not None
    assert set(meta) <= {"model_id", "status", "source_kind", "cwd_label", "last_activity_at"}


def test_schema_live_sequence_drives_states():
    raw = load_fixture("codex/live_sequence_v0174_schema.json")["raw"]
    m = SessionStateMachine()
    seen = []
    for msg in raw:
        for ev in ADAPTERS[P.CODEX].normalize(msg, ctx()).events:
            seen.append(m.apply(ev).value)
    assert "TESTING" in seen and "WAITING_APPROVAL" in seen
    i = seen.index("WAITING_APPROVAL")
    assert seen[i + 2] == "TESTING"  # serverRequest/resolved returns to the running tool
    assert "FAILED" not in seen  # error with willRetry=true is transient
    assert seen[-1] == "IDLE"


def test_thread_with_preview_and_title_is_not_kept():
    raw = {"jsonrpc": "2.0", "id": 3, "result": {"data": [{
        "id": "t", "status": {"type": "active", "activeFlags": ["waitingOnUserInput"]}, "source": "cli",
        "preview": "my private prompt", "name": "secret title", "path": "/Users/x/.codex/a.jsonl",
        "cwd": "/Users/x/work/aimon", "gitInfo": {"branch": "main"}, "sessionId": "s", "updatedAt": 1798522853}]}}
    r = ADAPTERS[P.CODEX].normalize(raw, ctx())
    dump = json.dumps({k: str(v) for k, v in r.sessions_seen["t"].items()}) + json.dumps(
        [e.payload for e in r.events], default=str)
    for bad in ("private prompt", "secret title", ".jsonl", "/Users/x", "main"):
        assert bad not in dump
    assert r.sessions_seen["t"]["cwd_label"] == "aimon"
    m = SessionStateMachine()
    for ev in r.events:
        m.apply(ev)
    assert m.state.value == "WAITING_INPUT"


def test_real_shape_snapshot_for_chiikawa():
    st = Store()
    seed_codex_real_shape(st, observed_at=datetime.now(timezone.utc))
    c = TestClient(create_app(st))
    snap = c.get("/api/v1/workspace/snapshot", params={"workspace": "demo"}).json()
    chi = next(e for e in snap["employees"] if e["display_name"] == "치이카와")
    assert chi["session_count"] == 5
    states = {s["provider_session_ref"]: s["state"] for s in snap["sessions"]}
    assert states["thr_real_01"] == "IDLE" and states["thr_real_05"] == "IDLE"
    q = next(v for v in snap["quotas"] if v["provider"] == "codex")
    assert q["status"] == "ok" and {w["remaining_pct"] for w in q["windows"]} == {62, 94}
    acct = st.ws("demo").accounts[P.CODEX]
    assert acct.plan_label == "plus" and acct.billing_mode.value == "subscription"
