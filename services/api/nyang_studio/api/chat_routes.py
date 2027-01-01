"""Chat / dispatch routes (/api/v1). Contract: docs/api/CHAT_API.md, packages/contracts.

Every route that can lead to a model call needs the X-Nyang-User-Action header, which the
UI sets to a fresh id on each click/Enter. That header is how a UserAction is made; no
background code can make one. Reads never queue anything.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..basepath import base_path
from ..domain.models import ProviderKind
from ..policy import QuotaRuleViolation
from ..chat import drivers
from ..chat.crosswalk import CrosswalkRelay, CrosswalkTarget, http_transport
from ..chat.fake_runner import run_pending
from ..chat.gate import ModelCallGate
from ..agentlink import tokens as agent_tokens
from ..chat.models import (COSTS_MODEL_TURN, ChatMessage, Conversation, ImportRequest, ModelChoice, Notification,
                           UserAction, Worktree)
from ..chat.service import RELAY_PROVIDERS, ChatError, ChatService
from ..chat.storage import ChatDB
from .security import COOKIE, Security, fingerprint


class _B(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectIn(_B):
    name: str = Field(..., min_length=1, max_length=80)
    roots: list[str] = Field(..., min_length=1, max_length=10)


class ConversationIn(_B):
    project_id: UUID
    employee_id: UUID
    work_folder: str
    mode: Literal["new", "resume"] = "new"
    resume_ref: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None


class ChoiceIn(_B):
    model: Optional[str] = None
    effort: Optional[str] = None


class MessageIn(_B):
    text: str = Field(..., min_length=1, max_length=50000)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=10)


class SteerIn(_B):
    text: str = Field(..., min_length=1, max_length=20000)


class ApprovalIn(_B):
    approval_key: str
    decision: str


class AttachmentIn(_B):
    filename: str
    mime: str
    data_base64: str


class MeetingIn(_B):
    project_id: UUID
    topic: str = Field(..., min_length=1, max_length=200)
    participants: list[UUID]


class MeetingMessageIn(_B):
    text: str = Field(..., min_length=1, max_length=20000)
    to: list[UUID] = Field(..., min_length=1)


class RelayIn(_B):
    message_id: UUID
    to: list[UUID] = Field(..., min_length=1)
    note: str = ""


class HandoffIn(_B):
    kind: Literal["handoff", "review"]
    from_conversation_id: UUID
    to_conversation_id: UUID
    goal: str = Field(..., min_length=1, max_length=2000)
    note: str = ""
    include_message_ids: list[UUID] = Field(default_factory=list, max_length=30)


class ModelCallsIn(_B):
    enabled: bool


class CrosswalkTargetIn(_B):
    to: Optional[str] = Field(None, max_length=80)
    crosswalk: Optional[str] = Field(None, max_length=80)
    agent_name: Optional[str] = Field(None, max_length=80, description="The friend's name on Crosswalk, e.g. 'Muse', '요밍 (dots)'")


class RelayTaskIn(_B):
    title: str = Field(..., min_length=1, max_length=300)
    note: str = Field("", max_length=20000)
    wake: bool = True


class ChatEventsIn(_B):
    conversation_id: UUID
    run_id: UUID
    raw: Any


class RootIn(_B):
    root: str = Field(..., min_length=1, max_length=1000)


class RunnerHelloIn(_B):
    chat: bool
    clis: dict[str, bool] = Field(default_factory=dict)


class LoginIn(_B):
    password: str = Field(..., min_length=1, max_length=200)
    label: str = Field("", max_length=60)


class SecretIn(_B):
    value: str = Field(..., min_length=8, max_length=500)


class PairIn(_B):
    code: str = Field(..., min_length=6, max_length=20)
    label: str = Field("", max_length=60)


class SettingsIn(_B):
    notify_enabled: Optional[bool] = None
    notify_preview: Optional[bool] = None
    agent_link_enabled: Optional[bool] = None


class ImportRequestIn(_B):
    project_id: UUID
    employee_id: UUID
    op: Literal["list", "read"]
    source_ref: Optional[str] = Field(None, max_length=100)
    work_folder: Optional[str] = None


class ManualImportIn(_B):
    project_id: UUID
    employee_id: UUID
    format: Literal["text", "chatgpt_export", "claude_export"]
    content: str = Field(..., min_length=1)
    index: int = Field(0, ge=0)
    work_folder: Optional[str] = None


class ManualPreviewIn(_B):
    format: Literal["text", "chatgpt_export", "claude_export"]
    content: str = Field(..., min_length=1)


class LocalResultIn(_B):
    command_id: str
    ok: bool
    data: Any = None
    error: Optional[str] = Field(None, max_length=2000)


class ReadIn(_B):
    up_to_seq: int = Field(..., ge=0)


class AgentTokenIn(_B):
    employee_id: UUID
    label: str = Field("", max_length=60)
    days: int = Field(30, ge=1, le=90)


class AgentTaskIn(_B):
    text: str = Field(..., min_length=1, max_length=20000)


def install(app: FastAPI, api_error, runner_token_ok, employees: dict[str, dict[UUID, Any]], data_dir: Path,
            gate_secret: Optional[str] = None, live_db: Optional[ChatDB] = None,
            security: Optional[Security] = None, secrets_box=None) -> dict[str, ChatService]:
    """employees: workspace → {employee_id: Employee}. live_db keeps live history on disk."""
    sec = security or Security(db=live_db, require_session=False)
    relay_key = (secrets_box.get("crosswalk_key") if secrets_box else None) or os.environ.get("NYANG_CROSSWALK_KEY")
    key_file = Path(os.environ.get("NYANG_CROSSWALK_KEY_FILE") or Path.home() / ".nyang-studio" / "crosswalk-key")
    if not relay_key and key_file.is_file() and not key_file.stat().st_mode & 0o077:
        relay_key = key_file.read_text().strip() or None  # 0600 file only; never logged
    services: dict[str, ChatService] = {}
    for ws, emps in employees.items():
        # live tickets are signed with the paired Runner token so the Mac can verify them; demo uses a throwaway key
        gate = ModelCallGate(secret=gate_secret) if (gate_secret and ws == "live") else ModelCallGate()
        relay = CrosswalkRelay(http_transport(relay_key)) if (relay_key and ws == "live") else None
        svc = ChatService(data_dir / ws, gate=gate, relay=relay,
                          employee_provider={eid: e.primary_provider for eid, e in emps.items() if e.primary_provider},
                          db=live_db if ws == "live" else None)
        svc.employee_names = {eid: e.display_name for eid, e in emps.items()}  # type: ignore[attr-defined]
        if ws == "demo":
            gate.model_calls_enabled = True  # demo never reaches a real model: the fake runner plays fixtures
        services[ws] = svc
    r = APIRouter(prefix="/api/v1")

    def svc_dep(workspace: Literal["live", "demo"] = Query("live")) -> ChatService:
        return services[workspace]

    def user_action(kind: str):
        async def dep(request: Request, x_nyang_user_action: Optional[str] = Header(None),
                      workspace: Literal["live", "demo"] = Query("live")):
            if not x_nyang_user_action or not (8 <= len(x_nyang_user_action) <= 80):
                raise api_error(428, "user_action_required",
                                "이 요청은 사용자가 직접 누른 동작이어야 해요 (X-Nyang-User-Action 헤더)")
            ref = request.scope.get("state", {}).get("ui_session_ref")
            fp = fingerprint(request.method, request.url.path, await request.body())
            try:
                sec.check_action(x_nyang_user_action, fp, workspace, kind, ref, kind in COSTS_MODEL_TURN)
            except ValueError:
                raise api_error(400, "bad_action_id", "동작 id는 영문·숫자·_-.: 8~80자예요")
            except LookupError:
                raise api_error(409, "action_id_reused", "같은 동작 id로 다른 요청을 보낼 수 없어요. 새로 눌러 주세요")
            except OverflowError:
                raise api_error(429, "too_many_actions", "1분에 보낼 수 있는 횟수를 넘었어요. 잠시 후 다시 눌러 주세요")
            return UserAction(kind=kind, client_action_id=x_nyang_user_action, origin="user_request", session_ref=ref)
        return dep

    def wrap(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except ChatError as e:
            raise api_error(e.status, e.code, str(e))
        except QuotaRuleViolation as e:
            raise api_error(409, "model_call_refused", str(e))

    def after_action(svc: ChatService, workspace: str) -> None:
        if workspace == "demo":
            run_pending(svc)

    # ---- settings (no model call)
    @r.get("/settings/model-calls")
    def get_model_calls(svc: ChatService = Depends(svc_dep)):
        return {"enabled": svc.gate.model_calls_enabled, "tickets_minted": svc.gate.minted,
                "rule": "사용자가 직접 지시하거나 승인한 작업만 모델을 불러요"}

    @r.patch("/settings/model-calls")
    def set_model_calls(body: ModelCallsIn, svc: ChatService = Depends(svc_dep),
                        _a: UserAction = Depends(user_action("settings"))):
        return svc.set_model_calls(body.enabled)

    @r.post("/settings/emergency-stop")
    def emergency_stop(svc: ChatService = Depends(svc_dep), _a: UserAction = Depends(user_action("interrupt"))):
        return svc.emergency_stop(_a)

    # ---- projects & options (no model call)
    @r.post("/projects")
    def add_project(body: ProjectIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.add_project, body.name, body.roots)

    @r.get("/projects")
    def list_projects(svc: ChatService = Depends(svc_dep)):
        return list(svc.state.projects.values())

    @r.post("/projects/{project_id}/roots")
    def add_root(project_id: UUID, body: RootIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.add_root, project_id, body.root)

    @r.get("/projects/{project_id}/history")
    def history(project_id: UUID, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.history, project_id)

    @r.get("/providers/{provider}/model-options")
    def options(provider: ProviderKind, svc: ChatService = Depends(svc_dep)):
        return drivers.model_options(provider, svc.state.codex_models)

    # ---- conversations
    @r.post("/conversations", response_model=Conversation)
    def create_conv(body: ConversationIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.create_conversation, project_id=body.project_id, employee_id=body.employee_id,
                    work_folder=body.work_folder, mode=body.mode, resume_ref=body.resume_ref,
                    choice=ModelChoice(model=body.model, effort=body.effort))

    @r.get("/conversations", response_model=list[Conversation])
    def list_conv(project_id: Optional[UUID] = None, employee_id: Optional[UUID] = None,
                  svc: ChatService = Depends(svc_dep)):
        cs = list(svc.state.conversations.values())
        if project_id:
            cs = [c for c in cs if c.project_id == project_id]
        if employee_id:
            cs = [c for c in cs if c.employee_id == employee_id]
        return sorted(cs, key=lambda c: c.updated_at, reverse=True)

    @r.patch("/conversations/{conv_id}/choice", response_model=Conversation)
    def set_choice(conv_id: UUID, body: ChoiceIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.set_choice, conv_id, ModelChoice(model=body.model, effort=body.effort))

    @r.get("/conversations/{conv_id}/messages", response_model=list[ChatMessage])
    def messages(conv_id: UUID, after_seq: int = Query(0, ge=0), svc: ChatService = Depends(svc_dep)):
        wrap(svc._conv, conv_id)
        svc.sync_agent_link()
        return [m for m in svc.state.messages[conv_id] if m.seq > after_seq]

    @r.post("/conversations/{conv_id}/messages", status_code=202)
    def send(conv_id: UUID, body: MessageIn, workspace: Literal["live", "demo"] = Query("live"),
             svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("send"))):
        out = wrap(svc.send, a.model_copy(update={"conversation_id": conv_id}), conv_id, body.text, body.attachment_ids)
        after_action(svc, workspace)
        return {k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v) for k, v in out.items()}

    @r.post("/conversations/{conv_id}/steer", status_code=202)
    def steer(conv_id: UUID, body: SteerIn, workspace: Literal["live", "demo"] = Query("live"),
              svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("steer"))):
        out = wrap(svc.steer, a, conv_id, body.text)
        after_action(svc, workspace)
        return {k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v) for k, v in out.items()}

    @r.post("/conversations/{conv_id}/interrupt", status_code=202)
    def interrupt(conv_id: UUID, workspace: Literal["live", "demo"] = Query("live"),
                  svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("interrupt"))):
        out = wrap(svc.interrupt, a, conv_id)
        after_action(svc, workspace)
        return out

    @r.post("/conversations/{conv_id}/approvals", status_code=202)
    def approve(conv_id: UUID, body: ApprovalIn, workspace: Literal["live", "demo"] = Query("live"),
                svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("approve"))):
        out = wrap(svc.decide_approval, a, conv_id, body.approval_key, body.decision)
        after_action(svc, workspace)
        return out

    @r.post("/conversations/{conv_id}/relay/check")
    def relay_check(conv_id: UUID, svc: ChatService = Depends(svc_dep),
                    _a: UserAction = Depends(user_action("relay_check"))):
        return wrap(svc.check_relay_replies, conv_id)

    @r.get("/conversations/{conv_id}/stream")
    async def stream(conv_id: UUID, request: Request, after_seq: int = Query(0, ge=0),
                     once: bool = Query(False), svc: ChatService = Depends(svc_dep)):
        import asyncio
        import json
        wrap(svc._conv, conv_id)

        async def gen():
            seen: dict[str, tuple[int, bool]] = {}
            yield "retry: 2000\n\n"
            tick = 0
            while True:
                if tick % 4 == 0:
                    svc.sync_agent_link()  # local DB read only
                tick += 1
                for m in list(svc.state.messages.get(conv_id, [])):
                    sig = (len(m.text), m.streaming)
                    if m.seq > after_seq and seen.get(str(m.id)) != sig:
                        seen[str(m.id)] = sig
                        yield f"id: {m.seq}\nevent: message\ndata: {json.dumps(m.model_dump(mode='json'), ensure_ascii=False)}\n\n"
                c = svc.state.conversations.get(conv_id)
                if c is None:
                    yield "event: deleted\ndata: {}\n\n"
                    return
                yield f"event: status\ndata: {json.dumps({'status': c.status})}\n\n"
                if once or await request.is_disconnected():
                    return
                await asyncio.sleep(0.5)
        return StreamingResponse(gen(), media_type="text/event-stream")

    # ---- attachments (no model call)
    @r.post("/attachments")
    def attach(body: AttachmentIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.add_attachment, body.filename, body.mime, body.data_base64)

    # ---- meetings
    @r.post("/meetings")
    def meeting(body: MeetingIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.create_meeting, body.project_id, body.topic, body.participants)

    @r.post("/meetings/{meeting_id}/messages", status_code=202)
    def meeting_send(meeting_id: UUID, body: MeetingMessageIn, workspace: Literal["live", "demo"] = Query("live"),
                     svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("meeting_send"))):
        out = wrap(svc.meeting_send, a, meeting_id, body.text, body.to)
        after_action(svc, workspace)
        return out

    @r.post("/meetings/{meeting_id}/relay", status_code=202)
    def meeting_relay(meeting_id: UUID, body: RelayIn, workspace: Literal["live", "demo"] = Query("live"),
                      svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("meeting_relay"))):
        out = wrap(svc.meeting_relay, a, meeting_id, body.message_id, body.to, body.note)
        after_action(svc, workspace)
        return out

    @r.get("/meetings/{meeting_id}")
    def meeting_get(meeting_id: UUID, svc: ChatService = Depends(svc_dep)):
        mt = svc.state.meetings.get(meeting_id)
        if not mt:
            raise api_error(404, "meeting_not_found", "회의를 찾을 수 없어요")
        timeline = sorted((m for c in mt.participants for m in svc.state.messages[c]), key=lambda m: m.created_at)
        return {"meeting": mt, "timeline": timeline}

    # ---- handoffs / reviews
    @r.post("/handoffs")
    def handoff(body: HandoffIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.draft_handoff, kind=body.kind, from_conv=body.from_conversation_id,
                    to_conv=body.to_conversation_id, goal=body.goal, note=body.note,
                    include_message_ids=body.include_message_ids)

    @r.post("/handoffs/{handoff_id}/send", status_code=202)
    def handoff_send(handoff_id: UUID, workspace: Literal["live", "demo"] = Query("live"),
                     svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("handoff_send"))):
        out = wrap(svc.send_handoff, a, handoff_id)
        after_action(svc, workspace)
        return {k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v) for k, v in out.items()}

    # ---- crosswalk targets (no model call, no secret)
    @r.put("/relay/crosswalk/targets/{employee_id}")
    def set_target(employee_id: UUID, body: CrosswalkTargetIn, svc: ChatService = Depends(svc_dep)):
        prov = svc.employee_provider.get(employee_id)
        if prov not in (ProviderKind.MUSE, ProviderKind.CHATGPT_DOTS, ProviderKind.PICKLE):
            raise api_error(400, "not_relay_friend", "Crosswalk는 Muse·Dots·Pickle 친구에게만 써요")
        if not (body.to or body.crosswalk or (body.agent_name or "").strip()):
            raise api_error(422, "target_required", "받는 이름(예: Muse) 또는 비공개 board 이름이 필요해요")
        name = svc.employee_names.get(employee_id, "friend")  # type: ignore[attr-defined]
        agent = {ProviderKind.MUSE: "Muse", ProviderKind.CHATGPT_DOTS: "dots", ProviderKind.PICKLE: "Pickle"}[prov]
        old = svc.state.crosswalk_targets.get(employee_id)
        t = CrosswalkTarget(friend=f"{name} ({agent})", to=body.to, crosswalk=body.crosswalk,
                            agent_name=(body.agent_name or "").strip() or None)
        if old:  # keep Studio's own activity record when the user edits the target
            for k in ("last_sent_at", "last_task_at", "last_reply_at", "last_checked_at", "status_text", "status_checked_at"):
                setattr(t, k, getattr(old, k))
        svc.set_crosswalk_target(employee_id, t)
        return {"employee_id": str(employee_id), "configured": True, "relay_connected": svc.relay is not None,
                "friend": svc.relay_friend_view(employee_id)}

    @r.get("/relay/crosswalk/friends")
    def relay_friends(svc: ChatService = Depends(svc_dep)):
        """Muse / Dots / Pickle friends with connection state and last activity. Local record only: no call."""
        return svc.relay_friends()

    @r.post("/relay/crosswalk/friends/{employee_id}/status")
    def relay_status(employee_id: UUID, svc: ChatService = Depends(svc_dep),
                     _a: UserAction = Depends(user_action("relay_check"))):
        """User pressed 상태 확인: one Crosswalk read of the board members (no AI)."""
        return wrap(svc.relay_status, employee_id)

    @r.post("/conversations/{conv_id}/relay/tasks", status_code=202)
    def relay_task(conv_id: UUID, body: RelayTaskIn, svc: ChatService = Depends(svc_dep),
                   a: UserAction = Depends(user_action("send"))):
        out = wrap(svc.assign_relay_task, a, conv_id, body.title, body.note, body.wake)
        return {k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v) for k, v in out.items()}

    # ---- pairing (one-time code from `python -m nyang_studio pair`)
    @r.post("/auth/pair")
    def pair(body: PairIn, response: Response):
        try:
            token, s = sec.pair(body.code, body.label)
        except PermissionError:
            raise api_error(401, "pairing_failed", "연결 코드가 틀렸거나 지났어요. 터미널에서 새 코드를 받아 주세요")
        _cookie(response, token)
        return {"paired": True, "csrf": s.csrf, "session_ref": s.ref}

    def _cookie(response: Response, token: str) -> None:
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path=base_path() + "/api/v1", max_age=30 * 86400,
                            secure=sec.secure_cookies)

    @r.post("/auth/login")
    def login(body: LoginIn, request: Request, response: Response):
        ip = request.client.host if request.client else "?"
        try:
            token, s = sec.login(body.password, ip, body.label)
        except OverflowError:
            raise api_error(429, "too_many_tries", "여러 번 틀려서 10분 동안 기다려야 해요")
        except PermissionError as e:
            if str(e) == "password_not_set":
                raise api_error(409, "password_not_set", "서버에서 비밀번호를 먼저 정해 주세요 (set-password)")
            raise api_error(401, "login_failed", "비밀번호가 맞지 않아요")
        _cookie(response, token)
        return {"paired": True, "csrf": s.csrf, "session_ref": s.ref}

    # ---- secrets (encrypted at rest; never returned)
    @r.put("/settings/secrets/{name}")
    def put_secret(name: Literal["crosswalk_key"], body: SecretIn, svc: ChatService = Depends(svc_dep),
                   _a: UserAction = Depends(user_action("settings"))):
        if secrets_box is None or svc.db is None:
            raise api_error(409, "secrets_unavailable", "이 작업실은 비밀값을 저장할 수 없어요 (마스터 키 없음)")
        secrets_box.set(name, body.value.strip())
        services["live"].relay = CrosswalkRelay(http_transport(body.value.strip()))
        return {"name": name, "set": True}

    @r.delete("/settings/secrets/{name}")
    def delete_secret(name: Literal["crosswalk_key"], svc: ChatService = Depends(svc_dep),
                      _a: UserAction = Depends(user_action("settings"))):
        if secrets_box is not None:
            secrets_box.delete(name)
        services["live"].relay = None
        return {"name": name, "set": False}

    @r.get("/auth/session")
    def auth_session(request: Request):
        s = sec.session(request.cookies.get(COOKIE))
        return {"paired": s is not None, "csrf": s.csrf if s else None,
                "required": sec.require_session, "session_ref": s.ref if s else None,
                "password_login": sec.password_set()}

    @r.post("/auth/logout")
    def logout(request: Request, response: Response):
        tok = request.cookies.get(COOKIE)
        if tok and sec.session(tok) and request.headers.get("x-nyang-csrf") == sec.session(tok).csrf:
            sec.logout(tok)
        response.delete_cookie(COOKIE, path=base_path() + "/api/v1")
        return {"paired": False}

    # ---- settings, backups, export, delete (no model call)
    @r.get("/settings")
    def get_settings(svc: ChatService = Depends(svc_dep)):
        return {**svc.state.settings, "model_calls_enabled": svc.gate.model_calls_enabled,
                "durable": svc.db is not None, "database": svc.db.kind if svc.db else None,
                "crosswalk_key_set": svc.relay is not None, "runner_connected_at": svc.db.kv_get("runner_seen_at") if svc.db else None,
                "runner": svc.runner_status(),
                "last_backup_at": svc.db.kv_get("last_backup_at") if svc.db else None}

    @r.patch("/settings")
    def patch_settings(body: SettingsIn, svc: ChatService = Depends(svc_dep),
                       _a: UserAction = Depends(user_action("settings"))):
        return wrap(svc.update_settings, **{k: v for k, v in body.model_dump().items() if v is not None})

    @r.post("/settings/backup")
    def backup_now(svc: ChatService = Depends(svc_dep), _a: UserAction = Depends(user_action("settings"))):
        if svc.db is None:
            raise api_error(409, "not_durable", "데모 작업실은 저장하지 않아요")
        return {"file": svc.db.backup().name}

    @r.get("/settings/backups")
    def backups(svc: ChatService = Depends(svc_dep)):
        return svc.db.list_backups() if svc.db else []

    @r.get("/projects/{project_id}/export")
    def export(project_id: UUID, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.export_project, project_id)

    @r.delete("/conversations/{conv_id}")
    def delete_conv(conv_id: UUID, svc: ChatService = Depends(svc_dep), _a: UserAction = Depends(user_action("delete"))):
        return wrap(svc.delete_conversation, conv_id)

    # ---- notifications (no model call)
    @r.get("/notifications", response_model=list[Notification])
    def notifications(after_seq: int = Query(0, ge=0), unread: bool = False, svc: ChatService = Depends(svc_dep)):
        return svc.list_notifications(after_seq, unread)

    @r.post("/notifications/read")
    def notifications_read(body: ReadIn, svc: ChatService = Depends(svc_dep)):
        return {"marked": svc.mark_read(body.up_to_seq)}

    # ---- import existing conversations (reads only)
    @r.post("/imports", response_model=ImportRequest, status_code=202)
    def import_request(body: ImportRequestIn, svc: ChatService = Depends(svc_dep),
                       a: UserAction = Depends(user_action("import"))):
        return wrap(svc.request_import, a, project_id=body.project_id, employee_id=body.employee_id, op=body.op,
                    source_ref=body.source_ref, work_folder=body.work_folder)

    @r.get("/imports/{import_id}", response_model=ImportRequest)
    def import_get(import_id: UUID, svc: ChatService = Depends(svc_dep)):
        req = svc.state.imports.get(import_id)
        if not req:
            raise api_error(404, "import_not_found", "가져오기 요청이 없어요")
        return req

    @r.post("/imports/manual/preview")
    def import_preview(body: ManualPreviewIn, svc: ChatService = Depends(svc_dep)):
        return wrap(svc.preview_manual, body.format, body.content)

    @r.post("/imports/manual", response_model=Conversation)
    def import_manual(body: ManualImportIn, svc: ChatService = Depends(svc_dep),
                      _a: UserAction = Depends(user_action("import"))):
        return wrap(svc.import_manual, project_id=body.project_id, employee_id=body.employee_id, fmt=body.format,
                    content=body.content, index=body.index, work_folder=body.work_folder)

    # ---- worktrees (user click; Runner runs git; no model call)
    @r.post("/conversations/{conv_id}/worktree", response_model=Worktree, status_code=202)
    def worktree_create(conv_id: UUID, svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("worktree"))):
        return wrap(svc.request_worktree, a, conv_id)

    @r.post("/worktrees/{wt_id}/diff", status_code=202)
    def worktree_diff(wt_id: UUID, svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("worktree"))):
        return wrap(svc.request_worktree_op, a, wt_id, "diff")

    @r.post("/worktrees/{wt_id}/remove", status_code=202)
    def worktree_remove(wt_id: UUID, svc: ChatService = Depends(svc_dep), a: UserAction = Depends(user_action("worktree"))):
        return wrap(svc.request_worktree_op, a, wt_id, "remove")

    @r.get("/worktrees", response_model=list[Worktree])
    def worktrees(conversation_id: Optional[UUID] = None, svc: ChatService = Depends(svc_dep)):
        return [w for w in svc.state.worktrees.values() if not conversation_id or w.conversation_id == conversation_id]

    # ---- agent link (Pickle calls a separate server; nothing here calls Pickle)
    @r.get("/agent-link/tokens")
    def agent_token_list(svc: ChatService = Depends(svc_dep)):
        return agent_tokens.listing(svc.db) if svc.db else []

    @r.post("/agent-link/tokens")
    def agent_token_create(body: AgentTokenIn, svc: ChatService = Depends(svc_dep),
                           _a: UserAction = Depends(user_action("settings"))):
        if svc.db is None:
            raise api_error(409, "agent_link_live_only", "에이전트 연결은 실제 작업실에서만 써요")
        prov = svc.employee_provider.get(body.employee_id)
        if prov not in RELAY_PROVIDERS:
            raise api_error(400, "not_relay_friend", "에이전트 연결 키는 피클 같은 수동 친구에게만 만들어요")
        out = agent_tokens.create(svc.db, prov.value, str(body.employee_id), body.label, body.days)
        return {**out, "note": "이 키는 지금 한 번만 보여요. 피클의 볼트(비밀값)에 저장해 주세요."}

    @r.delete("/agent-link/tokens/{ref}")
    def agent_token_revoke(ref: str, svc: ChatService = Depends(svc_dep), _a: UserAction = Depends(user_action("settings"))):
        if svc.db is None or not agent_tokens.revoke(svc.db, ref):
            raise api_error(404, "token_not_found", "그런 키가 없거나 이미 취소됐어요")
        return {"revoked": ref}

    @r.post("/conversations/{conv_id}/agent-tasks", status_code=202)
    def agent_task(conv_id: UUID, body: AgentTaskIn, svc: ChatService = Depends(svc_dep),
                   a: UserAction = Depends(user_action("send"))):
        out = wrap(svc.agent_link_send, a, conv_id, body.text)
        return {k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v) for k, v in out.items()}

    @r.get("/conversations/{conv_id}/agent-tasks")
    def agent_task_list(conv_id: UUID, svc: ChatService = Depends(svc_dep)):
        wrap(svc._conv, conv_id)
        svc.sync_agent_link()
        return svc.agent_tasks(conv_id)

    # ---- runner (token)
    last_seen = {"t": 0.0}

    def _seen(svc: ChatService) -> None:
        import time
        from datetime import datetime, timezone
        if svc.db is not None and time.monotonic() - last_seen["t"] > 30:
            last_seen["t"] = time.monotonic()
            svc.db.kv_set("runner_seen_at", datetime.now(timezone.utc).isoformat())

    @r.post("/runner/hello")
    def runner_hello(body: RunnerHelloIn, svc: ChatService = Depends(svc_dep), x_runner_token: Optional[str] = Header(None)):
        """The Mac says it is on, whether it takes chat, and which CLIs are installed."""
        runner_token_ok(x_runner_token)
        svc.runner_hello(chat=body.chat, clis=body.clis)
        _seen(svc)
        return {"ok": True}

    @r.post("/runner/local-results")
    def runner_local_results(body: LocalResultIn, svc: ChatService = Depends(svc_dep),
                             x_runner_token: Optional[str] = Header(None)):
        runner_token_ok(x_runner_token)
        return wrap(svc.ingest_local_result, body.command_id, body.ok, body.data, body.error)

    @r.get("/runner/notifications", response_model=list[Notification])
    def runner_notifications(after_seq: int = Query(0, ge=0), svc: ChatService = Depends(svc_dep),
                             x_runner_token: Optional[str] = Header(None)):
        runner_token_ok(x_runner_token)
        return svc.list_notifications(after_seq)

    @r.get("/runner/commands")
    def runner_commands(svc: ChatService = Depends(svc_dep), x_runner_token: Optional[str] = Header(None)):
        runner_token_ok(x_runner_token)
        svc.runner_hello(chat=True)
        _seen(svc)
        return [c.__dict__ for c in svc.take_commands()]

    @r.get("/runner/attachments/{sha}")
    def runner_attachment(sha: str, svc: ChatService = Depends(svc_dep), x_runner_token: Optional[str] = Header(None)):
        """The Mac Runner downloads a file the user attached, only by its sha256 (server setup)."""
        runner_token_ok(x_runner_token)
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise api_error(400, "bad_sha", "sha256 모양이 아니에요")
        a = next((a for a in svc.state.attachments.values() if a.sha256 == sha), None)
        if a is None or not Path(a.stored_path).is_file():
            raise api_error(404, "attachment_not_found", "첨부가 없어요")
        return Response(Path(a.stored_path).read_bytes(), media_type="application/octet-stream")

    @r.post("/runner/chat-events")
    def runner_events(body: ChatEventsIn, svc: ChatService = Depends(svc_dep), x_runner_token: Optional[str] = Header(None)):
        runner_token_ok(x_runner_token)
        return {"events": wrap(svc.ingest_chat_events, body.conversation_id, body.run_id, body.raw)}

    @r.post("/runner/codex-models")
    def runner_codex_models(models: list[dict], svc: ChatService = Depends(svc_dep), x_runner_token: Optional[str] = Header(None)):
        runner_token_ok(x_runner_token)
        return {"models": svc.set_codex_models(models)}

    app.include_router(r)
    return services
