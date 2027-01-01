from datetime import datetime, timezone
from uuid import uuid4

import pytest

from nyang_studio.adapters import ADAPTERS
from nyang_studio.adapters.base import NormalizeContext
from nyang_studio.adapters.claude_code import ClaudeCodeAdapter
from nyang_studio.demo import load_fixture
from nyang_studio.domain.models import (
    AuthMode, BillingMode, Capability, DataOrigin, EventType as E, ManualBrief, ProviderKind as P, Quality,
    SupportLevel, Verification,
)

NOW = datetime(2026, 12, 29, 4, 12, tzinfo=timezone.utc)


def ctx():
    return NormalizeContext(provider_account_id=uuid4(), observed_at=NOW, origin=DataOrigin.FIXTURE)


def run(provider, rel):
    return ADAPTERS[provider].normalize(load_fixture(rel)["raw"], ctx())


def test_every_provider_declares_all_capabilities_honestly():
    assert set(ADAPTERS) == set(P)
    for kind, ad in ADAPTERS.items():
        d = ad.descriptor()
        assert {c.capability for c in d.capabilities} == set(Capability), kind
        # Only what the user's Mac evidence (2026-12-29) showed may be device-verified.
        verified = {c.capability for c in d.capabilities if c.verification == Verification.DEVICE_VERIFIED}
        allowed = {P.CODEX: {Capability.OBSERVE, Capability.QUOTA}, P.CLAUDE_CODE: {Capability.OBSERVE},
                   P.ANTIGRAVITY: {Capability.QUOTA}}.get(kind, set())
        assert verified <= allowed, kind
        assert d.real_connection in ("not_probed", "manual")
    for k in (P.MUSE, P.PICKLE, P.CHATGPT_DOTS):
        caps = {c.capability: c.level for c in ADAPTERS[k].descriptor().capabilities}
        assert caps[Capability.OBSERVE] == SupportLevel.MANUAL
        assert caps[Capability.QUOTA] == SupportLevel.UNKNOWN


def test_codex_lifecycle():
    r = run(P.CODEX, "codex/session_lifecycle.json")
    types = [e.type for e in r.events]
    assert types.count(E.SESSION_DISCOVERED) == 2
    assert E.APPROVAL_REQUESTED in types
    tool = [e for e in r.events if e.type == E.TOOL_STARTED]
    assert [e.payload["tool_category"] for e in tool] == ["edit", "test"]
    assert r.sessions_seen["thr_demo_01"]["cwd_label"] == "aimon-demo"  # full path not kept
    c = r.contexts["thr_demo_01"]
    # context uses last-turn input over window, not the cumulative total
    assert c.used_tokens == 64000 and c.window_tokens == 258000
    assert c.used_pct == pytest.approx(24.81, abs=0.01)


def test_codex_rate_limits():
    r = run(P.CODEX, "codex/rate_limits.json")
    by = {q.bucket_id: q for q in r.quotas}
    assert by["primary"].used_pct == 82 and by["primary"].remaining_pct == 18
    assert by["primary"].window_minutes == 300 and by["primary"].quality == Quality.VERIFIED
    assert by["secondary"].remaining_pct == pytest.approx(58.5)
    assert by["primary"].resets_at.tzinfo is not None


def test_codex_rate_limits_never_fakes_numbers():
    r = run(P.CODEX, "codex/rate_limits_bad.json")
    for q in r.quotas:
        assert q.quality == Quality.UNAVAILABLE
        assert q.used_pct is None and q.remaining_pct is None
    assert {q.error_code for q in r.quotas} == {"out_of_range", "missing_usedPercent"}


@pytest.fixture
def dispatch_on(monkeypatch):
    from nyang_studio import policy
    monkeypatch.setattr(policy.POLICY, "dispatch_enabled", True)


def test_codex_refuses_unsafe_dispatch(dispatch_on):
    ad = ADAPTERS[P.CODEX]
    with pytest.raises(ValueError):
        ad.build_dispatch(prompt="x", cwd="/tmp", user_task_id="task-1", approval_policy="never")
    spec = ad.build_dispatch(prompt="x", cwd="/tmp", user_task_id="task-1")
    assert spec.argv == ["codex", "app-server"]
    assert spec.stdin_jsonrpc[0]["method"] == "initialize"


def test_claude_hooks_drop_content_and_track_approval():
    r = run(P.CLAUDE_CODE, "claude_code/hooks_session.json")
    for e in r.events:
        assert "prompt" not in e.payload and "tool_input" not in e.payload
    assert [e.payload.get("tool_category") for e in r.events if e.type == E.TOOL_STARTED] == ["read", "test"]
    assert r.events[-1].type == E.APPROVAL_REQUESTED


def test_claude_statusline_context_and_limits():
    r = run(P.CLAUDE_CODE, "claude_code/statusline.json")
    c = r.contexts["cc_demo_a"]
    assert c.used_pct == 31 and c.basis == "auto_compact_window" and c.window_tokens == 200000
    by = {q.bucket_id: q for q in r.quotas}
    assert by["five_hour"].remaining_pct == 76.5 and by["five_hour"].window_minutes == 300
    assert by["seven_day"].remaining_pct == 9


def test_claude_statusline_without_rate_limits_emits_no_quota():
    r = run(P.CLAUDE_CODE, "claude_code/statusline_no_limits.json")
    assert r.quotas == []
    c = r.contexts["cc_demo_b"]
    assert c.used_pct is None and c.used_tokens is None and c.quality == Quality.UNAVAILABLE


def test_claude_stream_json_and_cost_is_estimate():
    r = run(P.CLAUDE_CODE, "claude_code/stream_json.json")
    done = r.events[-1]
    assert done.type == E.TURN_COMPLETED and done.payload["cost_estimate_usd"] == 0.07
    assert r.sessions_seen["cc_studio_1"]["studio_owned"] is True


def test_claude_auth_status_maps_billing():
    assert ClaudeCodeAdapter.auth_from_status({"authMethod": "claude.ai"}) == (AuthMode.SUBSCRIPTION_LOGIN, BillingMode.SUBSCRIPTION)
    assert ClaudeCodeAdapter.auth_from_status({"authMethod": "api_key"})[1] == BillingMode.API_METERED
    assert ClaudeCodeAdapter.auth_from_status({})[1] == BillingMode.UNKNOWN


def test_claude_dispatch_uses_session_scoped_hooks_and_refuses_bypass(dispatch_on):
    ad = ADAPTERS[P.CLAUDE_CODE]
    settings = ad.hook_settings("http://127.0.0.1:47321/hook")
    spec = ad.build_dispatch(prompt="hi", cwd="/w", user_task_id="task-1", hook_settings=settings)
    assert "--settings" in spec.argv and spec.argv[-2:] == ["--", "hi"]
    assert all(g[0]["hooks"][0]["type"] == "http" for g in settings["hooks"].values())
    with pytest.raises(ValueError):
        ad.build_dispatch(prompt="hi", cwd="/w", user_task_id="task-1", permission_mode="bypassPermissions")


def test_antigravity_usage_flexible_and_verbatim_groups():
    r = run(P.ANTIGRAVITY, "antigravity/usage_rows.json")
    groups = {q.model_group: q for q in r.quotas}
    assert set(groups) == {"Gemini", "Claude/GPT", "Gemini Flash"}
    assert groups["Gemini"].remaining_pct == 99 and groups["Gemini"].used_pct == 1
    assert groups["Claude/GPT"].remaining_pct == 0  # a real 0 stays 0
    assert groups["Gemini Flash"].unit == "count" and groups["Gemini Flash"].remaining_count == 120
    assert all(q.quality == Quality.DERIVED and "schema_unpinned" in q.source for q in r.quotas)


def test_antigravity_api_key_unavailable():
    r = run(P.ANTIGRAVITY, "antigravity/usage_api_key.json")
    assert r.quotas == [] and r.warnings


def test_antigravity_acp():
    r = run(P.ANTIGRAVITY, "antigravity/acp_session.json")
    types = [e.type for e in r.events]
    assert types == [E.SESSION_STARTED, E.TURN_STARTED, E.TOOL_STARTED, E.TOOL_COMPLETED, E.APPROVAL_REQUESTED]
    assert r.events[-1].payload["answerable"] is True


def test_manual_brief_and_status():
    ad = ADAPTERS[P.MUSE]
    text = ad.build_brief(ManualBrief(provider=P.MUSE, employee_name="햄토리", goal="카드뉴스 아이디어 5개",
                                      deliverable_format="노션 표", constraints=["게시는 하지 않기"],
                                      approval_required_for=["외부 게시"]))
    assert "햄토리" in text and "게시는 하지 않기" in text
    r = ad.normalize({"employee_ref": "햄토리", "status": "done_reported"}, ctx())
    assert r.events[0].type == E.MANUAL_STATUS_SET and r.events[0].quality == Quality.MANUAL
    bad = ad.normalize({"employee_ref": "햄토리", "status": "working_hard"}, ctx())
    assert bad.events == [] and bad.warnings
