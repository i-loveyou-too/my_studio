"""Quota helpers: shared-account dedup, freshness, honest unknowns (ADR-0003)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable, Optional

from .models import Quality, QuotaWindow

STALE_AFTER = timedelta(minutes=15)


def pct_or_none(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if 0 <= f <= 100 else None


def remaining_from_used(used: Optional[float]) -> Optional[float]:
    return None if used is None else round(100.0 - used, 4)


def apply_freshness(q: QuotaWindow, now: datetime, stale_after: timedelta = STALE_AFTER) -> QuotaWindow:
    if q.quality in (Quality.VERIFIED, Quality.DERIVED) and now - q.observed_at > stale_after:
        return q.model_copy(update={"quality": Quality.STALE})
    if q.resets_at and now >= q.resets_at and q.quality != Quality.UNAVAILABLE:
        # The window already reset; the old number no longer describes it.
        return q.model_copy(update={"quality": Quality.STALE, "error_code": "window_reset_since_observed"})
    return q


def dedupe_account_windows(windows: Iterable[QuotaWindow]) -> list[QuotaWindow]:
    """One row per (account, model_group, bucket): newest observation wins.

    Several sessions on the same account share one limit; never sum or repeat it.
    """
    best: dict[tuple, QuotaWindow] = {}
    for w in windows:
        k = (w.provider_account_id, w.model_group, w.bucket_id)
        if k not in best or w.observed_at > best[k].observed_at:
            best[k] = w
    return sorted(best.values(), key=lambda w: (w.provider.value, w.model_group, w.bucket_id))
