"""In-memory store for the skeleton (PostgreSQL + outbox replaces it later, spec §6).

Two workspaces exist side by side:
- ``live``: real Runner data only. Fixture-origin data is rejected here (spec §0.7).
- ``demo``: sanitized fixtures only, every object marked origin=fixture.
"""
from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional
from uuid import UUID, uuid5, NAMESPACE_URL

from .adapters import ADAPTERS
from .adapters.base import NormalizeContext, NormalizeResult
from .budget.guard import BudgetGuard
from .domain.models import (
    Approval,
    AuthMode,
    BillingMode,
    ConnectionOverlay,
    DataOrigin,
    Employee,
    EventType,
    ImportedArtifact,
    ProviderAccount,
    ProviderKind,
    QuotaWindow,
    Session,
    SessionState,
    StudioEvent,
    utcnow,
)
from .domain.quota import apply_freshness, dedupe_account_windows
from .domain.state_machine import SessionStateMachine, overlay_for


def _id(*parts: str) -> UUID:
    return uuid5(NAMESPACE_URL, "nyang-studio:" + ":".join(parts))


# Names, roles and providers from spec §3.2. Skins are original placeholders (spec §3.2 last para).
FRIENDS = [
    ("치이카와", "개발·기능 구현·테스트", ProviderKind.CODEX, "skin.somteol-kong"),
    ("하치와레", "설계·코드 검수", ProviderKind.CLAUDE_CODE, "skin.soda-nyang"),
    ("우사기", "병렬 개발·조사·자동화", ProviderKind.ANTIGRAVITY, "skin.button-rabbit"),
    ("모몽가", "비서·개인 업무", ProviderKind.PICKLE, "skin.star-squirrel"),
    ("도라미", "기획·운영", ProviderKind.MUSE, "skin.user-import-pending"),
    ("햄토리", "콘텐츠·마케팅", ProviderKind.MUSE, "skin.user-import-pending"),
    ("여우", "연구·장기 프로젝트", ProviderKind.CHATGPT_DOTS, "skin.user-import-pending"),
]


class IngestRejected(ValueError):
    pass


@dataclass
class Workspace:
    key: str
    id: UUID
    origin: DataOrigin
    employees: dict[UUID, Employee] = field(default_factory=dict)
    accounts: dict[ProviderKind, ProviderAccount] = field(default_factory=dict)
    sessions: dict[tuple[UUID, str], Session] = field(default_factory=dict)
    machines: dict[tuple[UUID, str], SessionStateMachine] = field(default_factory=dict)
    quotas: list[QuotaWindow] = field(default_factory=list)
    events: list[StudioEvent] = field(default_factory=list)
    event_ids: set[UUID] = field(default_factory=set)
    seq_seen: dict[str, int] = field(default_factory=dict)
    approvals: dict[UUID, Approval] = field(default_factory=dict)
    artifacts: list[ImportedArtifact] = field(default_factory=list)
    last_runner_seen: Optional[datetime] = None
    budget: BudgetGuard = field(default_factory=BudgetGuard)

    def employee_for(self, provider: ProviderKind, ref: Optional[str] = None) -> Optional[UUID]:
        if ref and ref.startswith("manual:"):
            name = ref.split(":", 1)[1]
            for e in self.employees.values():
                if e.display_name == name:
                    return e.id
        for e in self.employees.values():
            if e.primary_provider == provider:
                return e.id
        return None


class Store:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.workspaces = {k: self._new_ws(k, o) for k, o in (("live", DataOrigin.LIVE), ("demo", DataOrigin.FIXTURE))}
        self._waiters: list[asyncio.Event] = []

    def _new_ws(self, key: str, origin: DataOrigin) -> Workspace:
        ws = Workspace(key=key, id=_id("ws", key), origin=origin)
        for name, role, prov, skin in FRIENDS:
            e = Employee(id=_id(key, "emp", name), workspace_id=ws.id, display_name=name, role=role,
                         skin_id=skin, primary_provider=prov)
            ws.employees[e.id] = e
        mascot = Employee(id=_id(key, "emp", "머랭"), workspace_id=ws.id, display_name="머랭",
                          role="사장님 대리·알림 안내", skin_id="skin.meringue-cat", is_mascot=True)
        ws.employees[mascot.id] = mascot
        for prov in ProviderKind:
            ws.accounts[prov] = ProviderAccount(id=_id(key, "acct", prov.value), workspace_id=ws.id,
                                                provider=prov, account_ref=f"{prov.value}-main")
        return ws

    def ws(self, key: str) -> Workspace:
        if key not in self.workspaces:
            raise KeyError(key)
        return self.workspaces[key]

    # ------------------------------------------------------------ ingest
    def ingest(self, ws_key: str, provider: ProviderKind, raw: Any, *, origin: DataOrigin,
               observed_at: Optional[datetime] = None, source_version: Optional[str] = None,
               runner_stream: Optional[str] = None, runner_seq: Optional[int] = None) -> dict[str, Any]:
        """Runner batches carry (runner_stream, runner_seq). Replays (seq <= last seen) are dropped,
        so at-least-once delivery from the Runner's local spool is safe (spec §6, §8)."""
        ws = self.ws(ws_key)
        if origin != ws.origin:
            raise IngestRejected(f"{origin.value} data cannot enter the {ws.key} workspace")
        if runner_stream is not None and runner_seq is not None:
            with self._lock:
                last = ws.seq_seen.get(runner_stream)
                if last is not None and runner_seq <= last:
                    return {"accepted": 0, "duplicates": 0, "replayed_batch": True, "quotas": 0, "warnings": []}
                ws.seq_seen[runner_stream] = runner_seq
        acct = ws.accounts[provider]
        ctx = NormalizeContext(provider_account_id=acct.id, observed_at=observed_at or utcnow(),
                               origin=origin, source_version=source_version)
        res = ADAPTERS[provider].normalize(raw, ctx)
        return self.apply(ws, provider, res)

    def apply(self, ws: Workspace, provider: ProviderKind, res: NormalizeResult) -> dict[str, Any]:
        accepted = dup = 0
        with self._lock:
            ws.last_runner_seen = utcnow()
            acct = ws.accounts[provider]
            if res.account_meta.get("plan_label"):
                acct.plan_label = str(res.account_meta["plan_label"])[:40]
            if res.account_meta.get("billing_mode"):
                acct.billing_mode = BillingMode(res.account_meta["billing_mode"])
            if res.account_meta.get("auth_mode"):
                acct.auth_mode = AuthMode(res.account_meta["auth_mode"])
            for ref, meta in res.sessions_seen.items():
                s = self._session(ws, provider, ref)
                if meta.get("last_activity_at"):
                    s.last_activity_at = meta["last_activity_at"]
                s.model_id = meta.get("model_id") or s.model_id
                s.cwd_label = meta.get("cwd_label") or s.cwd_label
                s.studio_owned = bool(meta.get("studio_owned")) or s.studio_owned
            for ev in res.events:
                if ev.event_id in ws.event_ids:
                    dup += 1
                    continue
                ref = ev.provider_session_ref
                ev = ev.model_copy(update={"workspace_id": ws.id, "ingested_at": utcnow()})
                ws.events.append(ev)
                ws.event_ids.add(ev.event_id)
                accepted += 1
                if ref:
                    s = self._session(ws, provider, ref)
                    m = ws.machines[(acct.id, ref)]
                    s.state = m.apply(ev)
                    s.active_tools = m.active_tools
                    s.state_confidence = m.confidence  # type: ignore[assignment]
                    s.observed_at = ev.observed_at
                    s.last_seq = ev.provider_sequence
                    if ev.type == EventType.MANUAL_STATUS_SET:
                        s.manual_status = ev.payload.get("manual_status")
                        s.last_user_sync_at = ev.observed_at
                    if ev.type == EventType.APPROVAL_REQUESTED:
                        a = Approval(provider=provider, provider_session_ref=ref,
                                     provider_request_id=str(ev.payload.get("request_id") or "") or None,
                                     action=str(ev.payload.get("action") or ev.payload.get("tool_name") or "permission"),
                                     scope_digest=str(ev.event_id), requested_at=ev.observed_at)
                        ws.approvals[a.id] = a
                    elif ev.type == EventType.APPROVAL_RESOLVED:
                        rid = ev.payload.get("request_id")
                        for a in ws.approvals.values():
                            if a.decided_at is None and a.provider == provider and a.provider_session_ref == ref and (
                                    rid is None or a.provider_request_id in (None, str(rid))):
                                a.decided_at = ev.observed_at
                                if ev.payload.get("decision") in ("approve", "deny"):
                                    a.decision = ev.payload["decision"]
                                break
            for ref, sample in res.contexts.items():
                if ref:
                    self._session(ws, provider, ref).context = sample
            ws.quotas = dedupe_account_windows(ws.quotas + res.quotas)
        self._notify()
        return {"accepted": accepted, "duplicates": dup, "replayed_batch": False,
                "quotas": len(res.quotas), "warnings": res.warnings}

    def _session(self, ws: Workspace, provider: ProviderKind, ref: str) -> Session:
        acct = ws.accounts[provider]
        key = (acct.id, ref)
        if key not in ws.sessions:
            ws.sessions[key] = Session(id=_id(ws.key, "sess", provider.value, ref), provider=provider,
                                       provider_account_id=acct.id, provider_session_ref=ref,
                                       employee_id=ws.employee_for(provider, ref), origin=ws.origin)
            ws.machines[key] = SessionStateMachine()
        return ws.sessions[key]

    # ------------------------------------------------------------ reads
    def sessions(self, ws_key: str, now: Optional[datetime] = None) -> list[Session]:
        ws = self.ws(ws_key)
        now = now or utcnow()
        out = []
        for s in ws.sessions.values():
            if s.state == SessionState.MANUAL:
                out.append(s.model_copy(update={"overlay": ConnectionOverlay.NOT_APPLICABLE}))
                continue
            out.append(s.model_copy(update={"overlay": overlay_for(s.observed_at, now)}))
        return sorted(out, key=lambda s: s.observed_at, reverse=True)

    def quotas(self, ws_key: str, now: Optional[datetime] = None) -> list[QuotaWindow]:
        now = now or utcnow()
        return [apply_freshness(q, now) for q in self.ws(ws_key).quotas]

    def events_after(self, ws_key: str, cursor: int, limit: int = 200) -> tuple[list[StudioEvent], int]:
        evs = self.ws(ws_key).events
        chunk = evs[cursor:cursor + limit]
        return chunk, cursor + len(chunk)

    # ------------------------------------------------------------ SSE wakeups
    def _notify(self) -> None:
        for w in list(self._waiters):
            w.set()

    async def wait_for_change(self, timeout: float) -> None:
        ev = asyncio.Event()
        self._waiters.append(ev)
        try:
            await asyncio.wait_for(ev.wait(), timeout)
        except asyncio.TimeoutError:
            pass
        finally:
            self._waiters.remove(ev)
