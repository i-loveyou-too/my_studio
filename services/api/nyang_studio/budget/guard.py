"""API budget guard (spec §12, ADR-0004).

- Monthly extra-API budget in KRW: notice at 25,000, soft stop 30,000, hard cap 50,000.
- Auto switch to API billing: OFF by default.
- Unknown billing mode or unknown price -> refuse automatic paid work.
- Reserve conservatively before a call, settle afterwards. Idempotent per key.
- This guards calls Studio makes. It cannot stop charges a provider already made
  elsewhere, so the UI must never say "guaranteed".
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Optional

from ..domain.models import BillingMode, utcnow

HARD_CAP_KRW = 50_000


@dataclass
class BudgetPolicy:
    monthly_target_krw: int = 30_000
    notice_at_krw: int = 25_000
    hard_cap_krw: int = HARD_CAP_KRW
    per_task_cap_krw: int = 5_000
    auto_switch_to_api: bool = False
    approved_exception_krw: int = 0  # user-approved raise above target; never above hard cap

    def __post_init__(self) -> None:
        if self.hard_cap_krw > HARD_CAP_KRW:
            raise ValueError("hard cap cannot exceed 50,000 KRW")
        if not (0 < self.notice_at_krw <= self.monthly_target_krw <= self.hard_cap_krw):
            raise ValueError("expect 0 < notice <= target <= hard cap")

    @property
    def effective_limit_krw(self) -> int:
        return min(self.monthly_target_krw + max(self.approved_exception_krw, 0), self.hard_cap_krw)


@dataclass
class Reservation:
    key: str
    period: str
    amount_krw: int
    task_id: Optional[str]
    state: Literal["reserved", "settled", "released"] = "reserved"
    settled_krw: Optional[int] = None
    billed_or_estimate: Optional[Literal["billed", "estimate"]] = None
    created_at: datetime = field(default_factory=utcnow)


@dataclass
class Decision:
    allowed: bool
    reason: str
    reservation: Optional[Reservation] = None
    notice: Optional[str] = None


class BudgetGuard:
    def __init__(self, policy: Optional[BudgetPolicy] = None) -> None:
        self.policy = policy or BudgetPolicy()
        self._lock = threading.Lock()
        self._res: dict[str, Reservation] = {}

    @staticmethod
    def period_of(ts: datetime) -> str:
        return ts.strftime("%Y-%m")

    def committed_krw(self, period: str) -> int:
        total = 0
        for r in self._res.values():
            if r.period != period:
                continue
            if r.state == "reserved":
                total += r.amount_krw
            elif r.state == "settled":
                total += r.settled_krw or 0
        return total

    def request(
        self,
        *,
        key: str,
        billing_mode: BillingMode,
        estimated_max_krw: Optional[int],
        task_id: Optional[str] = None,
        user_confirmed_api: bool = False,
        now: Optional[datetime] = None,
    ) -> Decision:
        now = now or utcnow()
        period = self.period_of(now)
        with self._lock:
            if key in self._res:
                r = self._res[key]
                return Decision(r.state == "reserved", "duplicate_request_same_reservation", r)
            if billing_mode == BillingMode.UNKNOWN:
                return Decision(False, "billing_mode_unknown")
            if billing_mode in (BillingMode.SUBSCRIPTION, BillingMode.FREE):
                return Decision(True, "no_krw_budget_needed")
            # API metered from here on.
            if not (self.policy.auto_switch_to_api or user_confirmed_api):
                return Decision(False, "api_auto_switch_off_needs_user_confirmation")
            if estimated_max_krw is None or estimated_max_krw <= 0:
                return Decision(False, "price_unknown")
            if estimated_max_krw > self.policy.per_task_cap_krw:
                return Decision(False, "over_per_task_cap")
            committed = self.committed_krw(period)
            after = committed + estimated_max_krw
            if after > self.policy.hard_cap_krw:
                return Decision(False, "hard_cap_50000")
            if after > self.policy.effective_limit_krw:
                return Decision(False, "monthly_budget_reached")
            r = Reservation(key=key, period=period, amount_krw=estimated_max_krw, task_id=task_id)
            self._res[key] = r
            notice = None
            if after >= self.policy.notice_at_krw:
                notice = f"이번 달 추가 API 사용 예정액이 {after:,}원이에요 (안내 기준 {self.policy.notice_at_krw:,}원)."
            return Decision(True, "reserved", r, notice)

    def settle(self, key: str, actual_krw: int, billed_or_estimate: Literal["billed", "estimate"]) -> Reservation:
        with self._lock:
            r = self._res[key]
            if r.state != "reserved":
                raise ValueError(f"reservation already {r.state}")
            r.state = "settled"
            r.settled_krw = max(actual_krw, 0)
            r.billed_or_estimate = billed_or_estimate
            return r

    def release(self, key: str) -> Reservation:
        with self._lock:
            r = self._res[key]
            if r.state == "reserved":
                r.state = "released"
            return r

    def summary(self, now: Optional[datetime] = None) -> dict:
        period = self.period_of(now or utcnow())
        reserved = sum(r.amount_krw for r in self._res.values() if r.period == period and r.state == "reserved")
        billed = sum(r.settled_krw or 0 for r in self._res.values()
                     if r.period == period and r.state == "settled" and r.billed_or_estimate == "billed")
        estimate = sum(r.settled_krw or 0 for r in self._res.values()
                       if r.period == period and r.state == "settled" and r.billed_or_estimate == "estimate")
        return {
            "period": period,
            "currency": "KRW",
            "reserved_krw": reserved,
            "settled_billed_krw": billed,
            "settled_estimate_krw": estimate,
            "committed_krw": reserved + billed + estimate,
            "notice_at_krw": self.policy.notice_at_krw,
            "monthly_target_krw": self.policy.monthly_target_krw,
            "effective_limit_krw": self.policy.effective_limit_krw,
            "hard_cap_krw": self.policy.hard_cap_krw,
            "auto_switch_to_api": self.policy.auto_switch_to_api,
            "disclaimer": "외부 결제 플랫폼에서 이미 생긴 비용은 Studio가 막을 수 없어요. 추정 비용은 청구액이 아니에요.",
        }
