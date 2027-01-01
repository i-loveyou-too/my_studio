"""FastAPI control plane skeleton — /api/v1 (spec §13).

Implemented: snapshot, providers, connection probe plan, employees, sessions, quotas,
costs/budget, approvals (read), manual brief/status/import, runner ingest (dev),
events (poll + SSE with cursor). Not yet: auth, tasks/runs/dispatch, memories, schedules,
scene layouts, WS runner channel (Mac / later phases).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import os
import uuid
from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..adapters import ADAPTERS
from ..budget.guard import BudgetPolicy
from ..domain.models import (
    BillingMode,
    Capability,
    DataOrigin,
    ErrorEnvelope,
    ImportedArtifact,
    ManualBrief,
    ProviderDescriptor,
    ProviderKind,
    Quality,
    QuotaWindow,
    Session,
    SupportLevel,
    utcnow,
)
from ..chat.secrets_store import MasterKeyMissing, Secrets, load_master_key
from ..chat.storage import ChatDB, open_db
from ..store import IngestRejected, Store
from . import chat_routes
from .security import LOOPBACK_HOSTS, GuardMiddleware, Security
from pathlib import Path

WorkspaceKey = Literal["live", "demo"]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retryable: bool = False):
        self.status, self.code, self.message, self.retryable = status, code, message, retryable


class ProviderStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    descriptor: ProviderDescriptor
    account_ref: str
    auth_mode: str
    billing_mode: str
    last_event_at: Optional[datetime] = None
    honest_label: str


class QuotaView(BaseModel):
    provider: ProviderKind
    windows: list[QuotaWindow]
    status: Literal["ok", "unavailable", "manual"]
    reason: Optional[str] = None


class Snapshot(BaseModel):
    workspace: WorkspaceKey
    origin: DataOrigin
    generated_at: datetime
    employees: list[dict[str, Any]]
    sessions: list[Session]
    quotas: list[QuotaView]
    approvals_pending: int
    budget: dict[str, Any]
    connections: dict[str, int]
    event_cursor: int


class ProbeRequest(BaseModel):
    provider: ProviderKind


class BudgetPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monthly_target_krw: Optional[int] = Field(None, ge=1)
    notice_at_krw: Optional[int] = Field(None, ge=1)
    per_task_cap_krw: Optional[int] = Field(None, ge=1)
    auto_switch_to_api: Optional[bool] = None
    approved_exception_krw: Optional[int] = Field(None, ge=0)


class ReserveReq(BaseModel):
    key: str = Field(..., min_length=8, description="idempotency key")
    billing_mode: BillingMode
    estimated_max_krw: Optional[int] = None
    task_id: Optional[str] = None
    user_confirmed_api: bool = False


class ManualStatus(BaseModel):
    employee_ref: str
    status: str


class IngestReq(BaseModel):
    provider: ProviderKind
    origin: DataOrigin = DataOrigin.LIVE
    source_version: Optional[str] = None
    runner_stream: Optional[str] = None
    runner_seq: Optional[int] = None
    raw: Any


def create_app(store: Optional[Store] = None, runner_token: Optional[str] = None,
               data_dir: Optional[str] = None, require_session: Optional[bool] = None,
               extra_hosts: Optional[set[str]] = None, ui_dir: Optional[str] = None,
               database_url: Optional[str] = None, public_host: Optional[str] = None) -> FastAPI:
    """Live chat history is kept when a database is given: NYANG_DATABASE_URL (server, PostgreSQL)
    or a data folder (Mac-only, SQLite). Then live routes also need a signed-in session (ADR 0008).
    Server mode (public_host / NYANG_PUBLIC_HOST): only that HTTPS host, Secure cookies,
    secrets encrypted with NYANG_MASTER_KEY (ADR 0010)."""
    app = FastAPI(title="냥's 작업실 API", version=__version__, openapi_url="/api/v1/openapi.json",
                  docs_url="/api/v1/docs")
    st = store or Store()
    token = runner_token or os.environ.get("NYANG_RUNNER_TOKEN")
    app.state.store = st
    data_given = data_dir or os.environ.get("NYANG_DATA_DIR")
    live_db = open_db(data_given, database_url)
    public = (public_host or os.environ.get("NYANG_PUBLIC_HOST") or "").strip().lower() or None
    secrets_box = None
    if live_db is not None:
        try:
            live_db.backup_if_stale()  # once per start, only if the last backup is a day old (no timer)
        except Exception as e:  # a failed backup must not stop the server; it shows in settings
            live_db.kv_set("last_backup_error", f"{type(e).__name__}: {str(e)[:200]}")
        try:
            secrets_box = Secrets(live_db, load_master_key(
                None if public else Path(data_given or Path.home() / ".nyang-studio") / "master-key"))
        except MasterKeyMissing:
            if public:
                raise  # a server never runs with secrets in the clear
    token = token or (secrets_box.get("runner_token") if secrets_box else None)
    app.state.secrets = secrets_box
    if require_session is None:
        require_session = live_db is not None and os.environ.get("NYANG_REQUIRE_SESSION", "1") != "0"
    hosts = set(LOOPBACK_HOSTS) | set(extra_hosts or ()) | {h for h in os.environ.get("NYANG_ALLOWED_HOSTS", "").split(",") if h}
    origins = {o for o in os.environ.get("NYANG_ALLOWED_ORIGINS", "").split(",") if o}
    if public:
        hosts.add(public)
        from ..basepath import public_origin
        origins |= {f"https://{public}", public_origin(public)} | {f"http://{h}:{p}" for h in ("127.0.0.1", "localhost") for p in ("8787",)}
    sec = Security(db=live_db, require_session=bool(require_session), allowed_hosts=hosts, allowed_origins=origins,
                   secure_cookies=bool(public))
    app.state.security = sec
    app.state.live_db = live_db
    app.add_middleware(GuardMiddleware, sec=sec)

    def _runner_token_ok(got: Optional[str]) -> None:
        if not token or not got or not hmac.compare_digest(token.encode(), got.encode()):
            raise ApiError(401, "runner_unauthorized", "paired runner token required")

    data_root = Path(data_dir or os.environ.get("NYANG_DATA_DIR") or (Path.home() / ".nyang-studio" / "data"))
    app.state.chat = chat_routes.install(
        app, ApiError, _runner_token_ok,
        {k: st.ws(k).employees for k in ("live", "demo")}, data_root, gate_secret=token, live_db=live_db, security=sec,
        secrets_box=secrets_box)

    @app.exception_handler(ApiError)
    async def _api_err(request: Request, exc: ApiError):
        env = ErrorEnvelope(code=exc.code, message=exc.message, trace_id=uuid.uuid4().hex, retryable=exc.retryable)
        return JSONResponse(status_code=exc.status, content={"error": env.model_dump()})

    def ws_dep(workspace: WorkspaceKey = Query("live", description="live = real data only, demo = fixtures only")):
        return workspace

    # ---------------------------------------------------------------- models for responses



    def honest_label(d: ProviderDescriptor) -> str:
        if d.integration == "manual":
            return "외부 서비스 · 자동 상태 조회 미지원"
        verified = [c.capability.value for c in d.capabilities if c.verification.value == "device_verified"]
        if verified:
            return "내 Mac에서 확인됨: " + ", ".join(verified)
        if d.real_connection == "not_probed":
            return "문서상 지원 · 아직 내 Mac에서 확인 안 됨"
        return d.real_connection

    def provider_statuses(ws_key: str) -> list[ProviderStatus]:
        ws = st.ws(ws_key)
        out = []
        for kind, ad in ADAPTERS.items():
            d = ad.descriptor()
            acct = ws.accounts[kind]
            last = max((e.observed_at for e in ws.events if e.provider == kind), default=None)
            out.append(ProviderStatus(descriptor=d, account_ref=acct.account_ref, auth_mode=acct.auth_mode.value,
                                      billing_mode=acct.billing_mode.value, last_event_at=last,
                                      honest_label=honest_label(d)))
        return out

    def quota_views(ws_key: str) -> list[QuotaView]:
        qs = st.quotas(ws_key)
        views = []
        for kind, ad in ADAPTERS.items():
            d = ad.descriptor()
            q_cap = next(c for c in d.capabilities if c.capability == Capability.QUOTA)
            mine = [q for q in qs if q.provider == kind]
            if d.integration == "manual":
                views.append(QuotaView(provider=kind, windows=[], status="manual",
                                       reason="이 서비스는 한도 조회 경로가 없어요"))
            elif not mine:
                views.append(QuotaView(provider=kind, windows=[], status="unavailable",
                                       reason="아직 관측값 없음" if q_cap.level != SupportLevel.UNKNOWN else "조회 경로 미확인"))
            else:
                ok = any(q.quality in (Quality.VERIFIED, Quality.DERIVED) for q in mine)
                views.append(QuotaView(provider=kind, windows=mine, status="ok" if ok else "unavailable",
                                       reason=None if ok else "값이 오래됐거나 조회 불가"))
        return views

    # ---------------------------------------------------------------- routes
    @app.get("/api/v1/health")
    def health():
        return {"ok": True, "version": __version__}

    @app.get("/api/v1/workspace/snapshot", response_model=Snapshot)
    def snapshot(ws_key: str = Depends(ws_dep)):
        ws = st.ws(ws_key)
        sess = st.sessions(ws_key)
        emp = []
        for e in ws.employees.values():
            mine = [s for s in sess if s.employee_id == e.id]
            emp.append({**e.model_dump(mode="json"), "session_count": len(mine),
                        "headline_state": mine[0].state.value if mine else None})
        statuses = provider_statuses(ws_key)
        connected = sum(1 for p in statuses if p.last_event_at is not None and p.descriptor.integration == "local_cli")
        return Snapshot(workspace=ws_key, origin=ws.origin, generated_at=utcnow(), employees=emp, sessions=sess,
                        quotas=quota_views(ws_key),
                        approvals_pending=sum(1 for a in ws.approvals.values() if a.decided_at is None),
                        budget=ws.budget.summary(),
                        connections={"observed": connected, "total": len(statuses)},
                        event_cursor=len(ws.events))

    @app.get("/api/v1/providers", response_model=list[ProviderStatus])
    def providers(ws_key: str = Depends(ws_dep)):
        return provider_statuses(ws_key)


    @app.post("/api/v1/connections/probe")
    def probe(req: ProbeRequest):
        ad = ADAPTERS[req.provider]
        steps = ad.probe_plan()
        return {"provider": req.provider, "status": "needs_runner",
                "message": "읽기 전용 점검은 Mac의 Studio Runner가 실행해요. 서버는 명령을 직접 실행하지 않아요.",
                "steps": [s.__dict__ for s in steps]}

    @app.get("/api/v1/employees")
    def employees(ws_key: str = Depends(ws_dep)):
        return [e.model_dump(mode="json") for e in st.ws(ws_key).employees.values()]

    @app.get("/api/v1/sessions", response_model=list[Session])
    def sessions(ws_key: str = Depends(ws_dep), employee_id: Optional[UUID] = None, project_id: Optional[UUID] = None):
        out = st.sessions(ws_key)
        if employee_id:
            out = [s for s in out if s.employee_id == employee_id]
        if project_id:
            out = [s for s in out if s.project_id == project_id]
        return out

    @app.get("/api/v1/quotas/current", response_model=list[QuotaView])
    def quotas(ws_key: str = Depends(ws_dep)):
        return quota_views(ws_key)

    @app.get("/api/v1/costs/summary")
    def costs(ws_key: str = Depends(ws_dep)):
        return st.ws(ws_key).budget.summary()


    @app.patch("/api/v1/budget-policy")
    def patch_budget(body: BudgetPatch, ws_key: str = Depends(ws_dep)):
        g = st.ws(ws_key).budget
        cur = g.policy.__dict__.copy()
        cur.update({k: v for k, v in body.model_dump().items() if v is not None})
        try:
            g.policy = BudgetPolicy(**cur)
        except ValueError as e:
            raise ApiError(422, "budget_policy_invalid", str(e))
        return g.summary()


    @app.post("/api/v1/budget/reservations")
    def reserve(body: ReserveReq, ws_key: str = Depends(ws_dep)):
        d = st.ws(ws_key).budget.request(**body.model_dump())
        if not d.allowed:
            raise ApiError(409, d.reason, "예산 정책상 지금은 실행할 수 없어요")
        return {"allowed": True, "reason": d.reason, "notice": d.notice,
                "reservation": d.reservation.__dict__ if d.reservation else None}

    @app.get("/api/v1/approvals")
    def approvals(ws_key: str = Depends(ws_dep)):
        return [a.model_dump(mode="json") for a in st.ws(ws_key).approvals.values()]

    # ---- manual providers
    MANUAL = {ProviderKind.MUSE, ProviderKind.PICKLE, ProviderKind.CHATGPT_DOTS}

    def manual_kind(provider: ProviderKind) -> ProviderKind:
        if provider not in MANUAL:
            raise ApiError(400, "not_manual_provider", "이 서비스는 수동 연결 대상이 아니에요")
        return provider

    @app.post("/api/v1/manual/{provider}/brief")
    def manual_brief(provider: ProviderKind, brief: ManualBrief):
        manual_kind(provider)
        if brief.provider != provider:
            raise ApiError(422, "provider_mismatch", "provider mismatch")
        return {"text": ADAPTERS[provider].build_brief(brief), "open_url": getattr(ADAPTERS[provider], "open_url", None),
                "label": "외부 서비스 · 자동 상태 조회 미지원"}


    @app.post("/api/v1/manual/{provider}/status")
    def manual_status(provider: ProviderKind, body: ManualStatus, ws_key: str = Depends(ws_dep)):
        manual_kind(provider)
        ws = st.ws(ws_key)
        res = st.ingest(ws_key, provider, body.model_dump(), origin=ws.origin)
        if res["warnings"]:
            raise ApiError(422, "manual_status_invalid", "; ".join(res["warnings"]))
        return res

    @app.post("/api/v1/artifacts/import")
    def import_artifact(art: ImportedArtifact, ws_key: str = Depends(ws_dep)):
        if art.kind == "link" and not (art.content_uri or "").startswith("https://"):
            raise ApiError(422, "link_must_be_https", "공유 링크는 https 주소만 받아요")
        st.ws(ws_key).artifacts.append(art)
        return art.model_dump(mode="json")

    # ---- runner ingest (dev path; real Runner uses authenticated WS /runner/connect)

    @app.post("/api/v1/runner/ingest")
    def ingest(body: IngestReq, ws_key: str = Depends(ws_dep), x_runner_token: Optional[str] = Header(None)):
        if ws_key == "live":
            if not token or not x_runner_token or not hmac.compare_digest(token.encode(), x_runner_token.encode()):
                raise ApiError(401, "runner_unauthorized", "paired runner token required")
        try:
            return st.ingest(ws_key, body.provider, body.raw, origin=body.origin, source_version=body.source_version,
                             runner_stream=body.runner_stream, runner_seq=body.runner_seq)
        except IngestRejected as e:
            raise ApiError(422, "origin_workspace_mismatch", str(e))

    # ---- events
    @app.get("/api/v1/events")
    def events(cursor: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=1000), ws_key: str = Depends(ws_dep)):
        evs, nxt = st.events_after(ws_key, cursor, limit)
        return {"events": [e.model_dump(mode="json") for e in evs], "next_cursor": nxt}

    @app.get("/api/v1/events/stream")
    async def stream(request: Request, cursor: int = Query(0, ge=0), ws_key: str = Depends(ws_dep),
                     once: bool = Query(False, description="send what is pending and close (tests)")):
        async def gen():
            cur = cursor
            yield "retry: 3000\n\n"
            while True:
                evs, nxt = st.events_after(ws_key, cur)
                for i, e in enumerate(evs):
                    yield f"id: {cur + i + 1}\nevent: studio\ndata: {json.dumps(e.model_dump(mode='json'), ensure_ascii=False)}\n\n"
                cur = nxt
                if once:
                    yield f"event: snapshot-hint\ndata: {json.dumps({'cursor': cur})}\n\n"
                    return
                if await request.is_disconnected():
                    return
                await st.wait_for_change(15.0)
                yield ": heartbeat\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream")

    ui = ui_dir or os.environ.get("NYANG_UI_DIR")
    if ui and Path(ui).is_dir():
        # Serve the Studio screen from the same origin, so the session cookie and CSRF header work.
        from fastapi.staticfiles import StaticFiles
        app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
    return app


app = create_app()
