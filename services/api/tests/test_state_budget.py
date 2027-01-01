from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from nyang_studio.budget.guard import BudgetGuard, BudgetPolicy
from nyang_studio.domain.models import (
    BillingMode, ConnectionOverlay, EventType as E, ProviderKind, Quality, QuotaWindow, SessionState as S,
    StudioEvent, TaskState as T,
)
from nyang_studio.domain.quota import apply_freshness, dedupe_account_windows
from nyang_studio.domain.state_machine import InvalidTransition, SessionStateMachine, overlay_for, transition_task

NOW = datetime(2026, 12, 29, 4, 0, tzinfo=timezone.utc)


def ev(t, **p):
    return StudioEvent(source="t", provider=ProviderKind.CODEX, observed_at=NOW, type=t, payload=p)


def test_state_machine_sticky_approval_and_priority():
    m = SessionStateMachine()
    m.apply(ev(E.SESSION_STARTED))
    assert m.state == S.IDLE
    m.apply(ev(E.TURN_STARTED))
    assert m.state == S.ACTIVE  # no thinking evidence -> generic
    m.apply(ev(E.TOOL_STARTED, tool_category="read", item_id="a"))
    m.apply(ev(E.TOOL_STARTED, tool_category="test", item_id="b"))
    assert m.state == S.TESTING and m.active_tools == 2
    m.apply(ev(E.APPROVAL_REQUESTED))
    m.apply(ev(E.TOOL_STARTED, tool_category="edit", item_id="c"))
    assert m.state == S.WAITING_APPROVAL  # not overwritten by tool events
    m.apply(ev(E.APPROVAL_RESOLVED, decision="approve"))
    assert m.state == S.TESTING
    m.apply(ev(E.TURN_COMPLETED, status="completed"))
    assert m.state == S.IDLE and m.active_tools == 0


def test_overlay():
    assert overlay_for(NOW, NOW + timedelta(seconds=30)) == ConnectionOverlay.ONLINE
    assert overlay_for(NOW, NOW + timedelta(seconds=90)) == ConnectionOverlay.STALE
    assert overlay_for(NOW, NOW + timedelta(minutes=30)) == ConnectionOverlay.OFFLINE
    assert overlay_for(NOW, NOW, connected=False) == ConnectionOverlay.OFFLINE


def test_task_completion_needs_acceptance():
    with pytest.raises(InvalidTransition):
        transition_task(T.WAITING_APPROVAL, T.COMPLETED)
    assert transition_task(T.WAITING_APPROVAL, T.COMPLETED, acceptance_passed=True) == T.COMPLETED
    with pytest.raises(InvalidTransition):
        transition_task(T.DRAFT, T.RUNNING)


def q(acct, used, at, group="g", bucket="primary", resets=None):
    return QuotaWindow(provider=ProviderKind.CODEX, provider_account_id=acct, model_group=group, bucket_id=bucket,
                       used_pct=used, remaining_pct=100 - used, observed_at=at, source="t",
                       quality=Quality.VERIFIED, resets_at=resets)


def test_shared_account_quota_counted_once_newest_wins():
    a = uuid4()
    rows = dedupe_account_windows([q(a, 10, NOW), q(a, 30, NOW + timedelta(minutes=1)), q(a, 20, NOW)])
    assert len(rows) == 1 and rows[0].used_pct == 30


def test_quota_freshness():
    a = uuid4()
    assert apply_freshness(q(a, 10, NOW), NOW + timedelta(minutes=20)).quality == Quality.STALE
    r = apply_freshness(q(a, 10, NOW, resets=NOW + timedelta(minutes=5)), NOW + timedelta(minutes=6))
    assert r.quality == Quality.STALE and r.error_code == "window_reset_since_observed"


def test_unavailable_quota_cannot_carry_numbers():
    with pytest.raises(ValueError):
        QuotaWindow(provider=ProviderKind.CODEX, provider_account_id=uuid4(), model_group="g", bucket_id="b",
                    used_pct=0, observed_at=NOW, source="t", quality=Quality.UNAVAILABLE)


# ---------------------------------------------------------------- budget
def test_budget_defaults_and_refusals():
    g = BudgetGuard()
    assert g.policy.auto_switch_to_api is False
    assert not g.request(key="k-unknown-1", billing_mode=BillingMode.UNKNOWN, estimated_max_krw=100).allowed
    assert g.request(key="k-sub-0001", billing_mode=BillingMode.SUBSCRIPTION, estimated_max_krw=None).allowed
    d = g.request(key="k-api-0001", billing_mode=BillingMode.API_METERED, estimated_max_krw=1000)
    assert not d.allowed and d.reason == "api_auto_switch_off_needs_user_confirmation"
    d = g.request(key="k-api-0002", billing_mode=BillingMode.API_METERED, estimated_max_krw=None, user_confirmed_api=True)
    assert d.reason == "price_unknown"


def test_budget_soft_stop_30k_notice_25k_and_idempotency():
    g = BudgetGuard(BudgetPolicy(per_task_cap_krw=50_000))
    d = g.request(key="k-a-000001", billing_mode=BillingMode.API_METERED, estimated_max_krw=26_000,
                  user_confirmed_api=True, now=NOW)
    assert d.allowed and d.notice
    again = g.request(key="k-a-000001", billing_mode=BillingMode.API_METERED, estimated_max_krw=26_000,
                      user_confirmed_api=True, now=NOW)
    assert again.reservation is d.reservation and g.committed_krw("2026-12") == 26_000
    d2 = g.request(key="k-b-000001", billing_mode=BillingMode.API_METERED, estimated_max_krw=5_000,
                   user_confirmed_api=True, now=NOW)
    assert not d2.allowed and d2.reason == "monthly_budget_reached"
    g.settle("k-a-000001", 20_000, "billed")  # releases 6,000 of the reservation
    assert g.request(key="k-c-000001", billing_mode=BillingMode.API_METERED, estimated_max_krw=9_000,
                     user_confirmed_api=True, now=NOW).allowed


def test_budget_hard_cap_50k_even_with_exception():
    with pytest.raises(ValueError):
        BudgetPolicy(hard_cap_krw=60_000)
    g = BudgetGuard(BudgetPolicy(per_task_cap_krw=50_000, approved_exception_krw=100_000))
    assert g.policy.effective_limit_krw == 50_000
    assert g.request(key="k-h-000001", billing_mode=BillingMode.API_METERED, estimated_max_krw=45_000,
                     user_confirmed_api=True, now=NOW).allowed
    d = g.request(key="k-h-000002", billing_mode=BillingMode.API_METERED, estimated_max_krw=6_000,
                  user_confirmed_api=True, now=NOW)
    assert not d.allowed and d.reason == "hard_cap_50000"


def test_budget_concurrent_reservations_never_exceed_limit():
    import threading
    g = BudgetGuard(BudgetPolicy(per_task_cap_krw=5_000))
    ok = []

    def go(i):
        d = g.request(key=f"k-con-{i:04d}", billing_mode=BillingMode.API_METERED, estimated_max_krw=4_000,
                      user_confirmed_api=True, now=NOW)
        if d.allowed:
            ok.append(i)

    ts = [threading.Thread(target=go, args=(i,)) for i in range(40)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(ok) == 7 and g.committed_krw("2026-12") == 28_000
