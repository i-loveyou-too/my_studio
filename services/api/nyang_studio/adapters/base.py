"""Provider adapter interface.

An adapter turns *raw provider output* (JSON-RPC messages, hook payloads, CLI JSON)
into normalized Studio objects. It never reads credential files, cookies or
transcripts, and builds subprocess argv lists only (no shell strings).

Real process spawning lives in the Runner (Mac). In the cloud skeleton, adapters
are exercised with sanitized fixtures.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from ..domain.models import (
    ContextSample,
    DataOrigin,
    ManualBrief,
    ProviderDescriptor,
    ProviderKind,
    QuotaWindow,
    StudioEvent,
)


@dataclass
class NormalizeContext:
    provider_account_id: UUID
    observed_at: datetime
    origin: DataOrigin = DataOrigin.LIVE
    source_version: Optional[str] = None


@dataclass
class NormalizeResult:
    events: list[StudioEvent] = field(default_factory=list)
    quotas: list[QuotaWindow] = field(default_factory=list)
    contexts: dict[str, ContextSample] = field(default_factory=dict)  # session_ref -> sample
    sessions_seen: dict[str, dict[str, Any]] = field(default_factory=dict)  # session_ref -> meta
    warnings: list[str] = field(default_factory=list)
    account_meta: dict[str, Any] = field(default_factory=dict)  # e.g. {"plan_label": "plus"}; never ids

    def extend(self, other: "NormalizeResult") -> None:
        self.events += other.events
        self.quotas += other.quotas
        self.contexts.update(other.contexts)
        for k, v in other.sessions_seen.items():
            self.sessions_seen.setdefault(k, {}).update({kk: vv for kk, vv in v.items() if vv is not None})
        self.warnings += other.warnings
        self.account_meta.update(other.account_meta)


@dataclass
class ProbeStep:
    """A read-only check the Mac Runner performs. ``argv`` is never shell-interpolated."""

    id: str
    argv: list[str]
    purpose: str
    costs_model_turn: bool = False
    needs_user_consent: bool = False
    expect: str = ""


@dataclass
class CommandSpec:
    argv: list[str]
    stdin_jsonrpc: Optional[list[dict[str, Any]]] = None
    env_allow: list[str] = field(default_factory=list)
    notes: str = ""


def epoch_to_dt(v: Any) -> Optional[datetime]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        # tolerate ms
        if v > 10_000_000_000:
            v = v / 1000
        return datetime.fromtimestamp(v, tz=timezone.utc)
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


class ProviderAdapter(ABC):
    kind: ProviderKind
    adapter_version = "0.0.1"

    @abstractmethod
    def descriptor(self) -> ProviderDescriptor: ...

    def probe_plan(self) -> list[ProbeStep]:
        return []

    def normalize(self, raw: Any, ctx: NormalizeContext) -> NormalizeResult:  # pragma: no cover - manual adapters
        r = NormalizeResult()
        r.warnings.append(f"{self.kind.value}: no automatic normalization (manual provider)")
        return r

    def build_dispatch(self, *, prompt: str, cwd: str, user_task_id: Optional[str] = None, **kw: Any) -> CommandSpec:
        raise NotImplementedError(f"{self.kind.value} has no supported dispatch")

    def build_brief(self, brief: ManualBrief) -> str:
        raise NotImplementedError
