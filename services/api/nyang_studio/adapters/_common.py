from __future__ import annotations

from typing import Any, Optional

from ..domain.models import (
    DataOrigin,
    EventType,
    ProviderKind,
    Quality,
    Sensitivity,
    StudioEvent,
)
from .base import NormalizeContext


def mk_event(kind: ProviderKind, source: str, ctx: NormalizeContext, etype: EventType,
             session_ref: Optional[str], payload: Optional[dict[str, Any]] = None,
             seq: Optional[int] = None, quality: Quality = Quality.VERIFIED,
             observed_at=None) -> StudioEvent:
    return StudioEvent(
        source=source,
        source_version=ctx.source_version,
        provider=kind,
        provider_account_id=ctx.provider_account_id,
        provider_session_ref=session_ref,
        provider_sequence=seq,
        observed_at=observed_at or ctx.observed_at,
        type=etype,
        quality=quality,
        payload=payload or {},
        sensitivity=Sensitivity.METADATA,
        origin=ctx.origin,
    )


TEST_HINTS = ("pytest", "npm test", "pnpm test", "yarn test", "go test", "cargo test",
              "jest", "vitest", "unittest", "make test", "npx playwright")


def looks_like_test(cmd: Any) -> bool:
    if isinstance(cmd, list):
        cmd = " ".join(str(c) for c in cmd)
    if not isinstance(cmd, str):
        return False
    c = cmd.lower()
    return any(h in c for h in TEST_HINTS)


def is_fixture(ctx: NormalizeContext) -> bool:
    return ctx.origin == DataOrigin.FIXTURE
