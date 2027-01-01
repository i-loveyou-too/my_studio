"""Claude Code 2.1.358 and Antigravity 1.6.5 shapes captured on the user's Mac (2026-12-29 06:10Z)."""
from datetime import datetime, timezone
from uuid import uuid4

from nyang_studio.adapters import ADAPTERS
from nyang_studio.adapters.base import NormalizeContext
from nyang_studio.demo import load_fixture
from nyang_studio.domain.models import DataOrigin, EventType as E, ProviderKind as P, Quality
from nyang_studio.store import Store

NOW = datetime(2026, 12, 29, 6, 15, tzinfo=timezone.utc)
ctx = lambda: NormalizeContext(provider_account_id=uuid4(), observed_at=NOW, origin=DataOrigin.FIXTURE)  # noqa: E731


def test_agy_usage_real_shape():
    r = ADAPTERS[P.ANTIGRAVITY].normalize(load_fixture("antigravity/usage_v1_6_5_real.json")["raw"], ctx())
    assert not r.warnings
    by = {q.bucket_id: q for q in r.quotas}
    assert set(by) == {"gemini-weekly", "gemini-5h", "3p-weekly", "3p-5h"}
    assert by["gemini-5h"].model_group == "Gemini Models" and by["3p-weekly"].model_group == "Claude and GPT models"
    assert by["gemini-5h"].window_minutes == 300 and by["gemini-weekly"].window_minutes == 10080
    assert all(q.remaining_pct == 100 and q.used_pct == 0 and q.quality == Quality.VERIFIED for q in r.quotas)
    assert by["gemini-weekly"].resets_at.isoformat() == "2027-01-05T06:10:19+00:00"
    assert by["3p-5h"].resets_at is None  # the provider gave no reset time; none invented


def test_agy_usage_names_fall_back_to_tsv_when_redacted():
    raw = load_fixture("antigravity/usage_v1_6_5_real.json")["raw"]
    for g in raw["command"]["data"]["groups"]:
        g["name"] = "<redacted:str>"
    r = ADAPTERS[P.ANTIGRAVITY].normalize(raw, ctx())
    assert {q.model_group for q in r.quotas} == {"Gemini Models", "Claude and GPT models"}


def test_claude_auth_status_real_sets_subscription_without_identity():
    st = Store()
    st.ingest("demo", P.CLAUDE_CODE, load_fixture("claude_code/auth_status_v2_1_358_real.json")["raw"],
              origin=DataOrigin.FIXTURE, observed_at=NOW)
    acct = st.ws("demo").accounts[P.CLAUDE_CODE]
    assert acct.billing_mode.value == "subscription" and acct.auth_mode.value == "subscription_login"
    assert acct.plan_label == "pro"


def test_claude_agents_real_shape():
    r = ADAPTERS[P.CLAUDE_CODE].normalize(load_fixture("claude_code/agents_v2_1_358_real.json")["raw"], ctx())
    assert [e.type for e in r.events] == [E.SESSION_DISCOVERED]
    assert r.events[0].payload["initial_state"] == "IDLE"
    assert set(r.sessions_seen["cc_real_01"]) <= {"cwd_label", "last_activity_at"}
    unknown = ADAPTERS[P.CLAUDE_CODE].normalize([{"pid": 1, "sessionId": "x", "kind": "bg", "status": "mystery"}], ctx())
    assert unknown.events[0].payload["initial_state"] == "UNKNOWN"
