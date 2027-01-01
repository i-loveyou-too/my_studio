"""Chat service: conversations, runs, meetings, handoffs, history.

Every method that leads to a model call takes a UserAction and goes through
ModelCallGate.mint → consume → queue. Nothing here runs on a timer, and no code path
reacts to an incoming assistant reply by sending another prompt (no auto meetings,
no auto summaries, no auto greetings).
"""
from __future__ import annotations

import base64
import functools
import hashlib
import json
import os
import re
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from ..domain.models import ProviderKind, utcnow
from ..policy import QuotaRuleViolation
from . import drivers, importers, stream
from .crosswalk import CrosswalkRelay, CrosswalkTarget
from .gate import FREE_COMMANDS, LOCAL_COMMANDS, ModelCallGate, Ticket
from .models import (
    CHAT_PROVIDERS, Attachment, ChatMessage, Conversation, Handoff, ImportRequest, Meeting, ModelChoice, Notification,
    Project, Run, UserAction, Worktree,
)
from .storage import ChatDB

MAX_ATTACHMENT = 10 * 1024 * 1024
MIME_OK = {"image/png", "image/jpeg", "image/webp", "image/gif", "text/plain", "text/markdown", "text/csv",
           "application/json", "application/pdf"}
MAX_MEETING_PARTICIPANTS = 6
RELAY_PROVIDERS = {ProviderKind.MUSE, ProviderKind.CHATGPT_DOTS, ProviderKind.PICKLE}
# Friends that reach Studio through its own agent link (MCP/REST). Crosswalk is optional for them.
AGENT_LINK_PROVIDERS = {ProviderKind.PICKLE}


class ChatError(ValueError):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.status = code, status


@dataclass
class QueuedCommand:
    id: str
    run_id: str
    conversation_id: str
    provider: str
    command_type: str
    payload: dict[str, Any]
    ticket: Optional[dict[str, Any]]
    created_at: str


@dataclass
class ChatState:
    projects: dict[UUID, Project] = field(default_factory=dict)
    conversations: dict[UUID, Conversation] = field(default_factory=dict)
    messages: dict[UUID, list[ChatMessage]] = field(default_factory=dict)
    attachments: dict[UUID, Attachment] = field(default_factory=dict)
    runs: dict[UUID, Run] = field(default_factory=dict)
    meetings: dict[UUID, Meeting] = field(default_factory=dict)
    handoffs: dict[UUID, Handoff] = field(default_factory=dict)
    queue: list[QueuedCommand] = field(default_factory=list)
    actions_seen: dict[str, Any] = field(default_factory=dict)  # client_action_id → result (idempotent retries)
    pending_approvals: dict[str, dict[str, Any]] = field(default_factory=dict)
    crosswalk_targets: dict[UUID, CrosswalkTarget] = field(default_factory=dict)  # employee → target
    codex_models: Optional[list[dict]] = None
    active_turn: dict[UUID, str] = field(default_factory=dict)
    notifications: list[Notification] = field(default_factory=list)
    imports: dict[UUID, ImportRequest] = field(default_factory=dict)
    worktrees: dict[UUID, Worktree] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_SETTINGS))


DEFAULT_SETTINGS = {"notify_enabled": True, "notify_preview": False, "agent_link_enabled": False}
RUNNER_GONE_S = 25  # the Runner calls every 2s (chat) and 10s (hello)
BUSY = ("queued", "running", "waiting_approval")
AGENT_STATUSES = {"received", "working", "needs_owner", "blocked"}


def _title(text: str) -> str:
    """A conversation is named after the first line the user sent (no model call)."""
    line = next((x.strip() for x in re.sub(r"^\[회의: [^\]]*\]\n", "", text).splitlines() if x.strip()), "")
    return line[:60]


def _table(o: Any) -> tuple[str, Optional[str], int]:
    if isinstance(o, Project):
        return "projects", None, 0
    if isinstance(o, Conversation):
        return "conversations", str(o.project_id), 0
    if isinstance(o, ChatMessage):
        return "messages", str(o.conversation_id), o.seq
    if isinstance(o, Attachment):
        return "attachments", None, 0
    if isinstance(o, Run):
        return "runs", str(o.conversation_id), 0
    if isinstance(o, Meeting):
        return "meetings", str(o.project_id), 0
    if isinstance(o, Handoff):
        return "handoffs", str(o.project_id), 0
    if isinstance(o, Notification):
        return "notifications", str(o.conversation_id), o.seq
    if isinstance(o, ImportRequest):
        return "imports", str(o.project_id), 0
    if isinstance(o, Worktree):
        return "worktrees", str(o.conversation_id), 0
    raise TypeError(type(o))


def persists(fn):
    """Write what the call changed to SQLite when the outermost public call returns."""
    @functools.wraps(fn)
    def wrapper(self, *a, **kw):
        self._depth += 1
        try:
            return fn(self, *a, **kw)
        finally:
            self._depth -= 1
            if self._depth == 0:
                self._flush()
    return wrapper


class ChatService:
    def __init__(self, data_dir: Path, gate: Optional[ModelCallGate] = None,
                 relay: Optional[CrosswalkRelay] = None, employee_provider: Optional[dict[UUID, ProviderKind]] = None,
                 db: Optional[ChatDB] = None):
        self.state = ChatState()
        self.gate = gate or ModelCallGate()
        self.relay = relay
        self.data_dir = Path(data_dir)
        self.employee_provider = employee_provider or {}
        self._lock = threading.RLock()
        self.runner_at: Optional[datetime] = None  # last time the Mac Runner called (kept in memory only)
        self.runner_chat = False
        self.runner_clis: Optional[dict[str, bool]] = None
        self._dirty: dict[int, Any] = {}
        self._depth = 0
        self.db = db
        if db is not None:
            self.gate.mark_used = db.mark_ticket_used
            self._load()

    # ------------------------------------------------------------ persistence
    def _mark(self, *objs: Any) -> None:
        for o in objs:
            if o is not None:
                self._dirty[id(o)] = o

    def _flush(self) -> None:
        dirty, self._dirty = list(self._dirty.values()), {}
        if self.db is None:
            return
        with self._lock, self.db.tx():
            for o in dirty:
                table, parent, sort = _table(o)
                self.db.upsert(table, str(o.id), o.model_dump_json(), parent, sort)
            self.db.replace_all("command_queue", [(q.id, i, json.dumps(asdict(q), ensure_ascii=False))
                                                  for i, q in enumerate(self.state.queue)])
            self.db.replace_all("approvals", [(k, json.dumps(v, ensure_ascii=False)) for k, v in self.state.pending_approvals.items()])
            self.db.replace_all("crosswalk_targets", [(str(k), json.dumps(asdict(v), ensure_ascii=False))
                                                      for k, v in self.state.crosswalk_targets.items()])
            self.db.kv_set("model_calls_enabled", self.gate.model_calls_enabled)
            self.db.kv_set("settings", self.state.settings)
            self.db.kv_set("codex_models", self.state.codex_models)
            self.db.kv_set("active_turn", {str(k): v for k, v in self.state.active_turn.items()})

    def _load(self) -> None:
        db, st = self.db, self.state
        assert db is not None
        for b in db.load("projects"):
            p = Project.model_validate_json(b); st.projects[p.id] = p
        for b in db.load("conversations"):
            c = Conversation.model_validate_json(b); st.conversations[c.id] = c; st.messages[c.id] = []
        for b in db.load("messages"):
            m = ChatMessage.model_validate_json(b)
            st.messages.setdefault(m.conversation_id, []).append(m)
        for ms in st.messages.values():
            ms.sort(key=lambda m: m.seq)
            first = next((m for m in ms if m.role == "user"), None)
            conv = st.conversations.get(ms[0].conversation_id) if ms else None
            if first and conv and conv.title is None:
                conv.title = _title(first.text)
        for b in db.load("attachments"):
            a = Attachment.model_validate_json(b); st.attachments[a.id] = a
        for b in db.load("runs"):
            r = Run.model_validate_json(b); st.runs[r.id] = r
        for b in db.load("meetings"):
            m = Meeting.model_validate_json(b); st.meetings[m.id] = m
        for b in db.load("handoffs"):
            h = Handoff.model_validate_json(b); st.handoffs[h.id] = h
        st.notifications = sorted((Notification.model_validate_json(b) for b in db.load("notifications")), key=lambda n: n.seq)
        for b in db.load("imports"):
            i = ImportRequest.model_validate_json(b); st.imports[i.id] = i
        for b in db.load("worktrees"):
            w = Worktree.model_validate_json(b); st.worktrees[w.id] = w
        st.queue = [QueuedCommand(**json.loads(r[2])) for r in db.rows("command_queue")]
        st.pending_approvals = {r[0]: json.loads(r[1]) for r in db.rows("approvals")}
        st.crosswalk_targets = {UUID(r[0]): CrosswalkTarget(**json.loads(r[1])) for r in db.rows("crosswalk_targets")}
        self.gate.model_calls_enabled = bool(db.kv_get("model_calls_enabled", False))
        st.settings = {**DEFAULT_SETTINGS, **(db.kv_get("settings") or {})}
        st.codex_models = db.kv_get("codex_models")
        st.active_turn = {UUID(k): v for k, v in (db.kv_get("active_turn") or {}).items()}
        # A restart loses track of runs in flight. Say so instead of showing "working" forever.
        for c in st.conversations.values():
            if c.status in BUSY:
                c.status = "interrupted"
                self._add(c.id, role="system", text="서버를 다시 켜서 진행 상태를 알 수 없어요. 필요하면 다시 보내 주세요.",
                          data={"restart": True})
        self._flush()

    # ------------------------------------------------------------ projects & folders
    def add_project(self, name: str, roots: list[str]) -> Project:
        clean = []
        for r in roots:
            p = Path(r)
            if not p.is_absolute():
                raise ChatError("root_not_absolute", f"{r}: 절대 경로만 등록할 수 있어요")
            clean.append(str(p.resolve()))
        pr = Project(name=name, roots=clean)
        self.state.projects[pr.id] = pr
        self._mark(pr)
        return pr

    def add_root(self, project_id: UUID, root: str) -> Project:
        pr = self.state.projects.get(project_id)
        if not pr:
            raise ChatError("project_not_found", "프로젝트가 없어요", 404)
        p = Path(root)
        if not p.is_absolute():
            raise ChatError("root_not_absolute", f"{root}: 절대 경로만 등록할 수 있어요")
        real = str(p.resolve())
        if real not in pr.roots:
            pr.roots.append(real)
            self._mark(pr)
        return pr

    def check_folder(self, project_id: UUID, folder: str) -> str:
        pr = self.state.projects.get(project_id)
        if not pr:
            raise ChatError("project_not_found", "프로젝트가 없어요", 404)
        real = Path(folder).resolve()
        for root in pr.roots + pr.worktree_roots:
            if real == Path(root) or Path(root) in real.parents:
                return str(real)
        raise ChatError("folder_outside_project", "작업 폴더는 프로젝트에 등록한 폴더 안이어야 해요")

    # ------------------------------------------------------------ conversations (no model call)
    def create_conversation(self, *, project_id: UUID, employee_id: UUID, work_folder: str,
                            mode: str = "new", resume_ref: Optional[str] = None,
                            choice: Optional[ModelChoice] = None) -> Conversation:
        provider = self.employee_provider.get(employee_id)
        if provider is None:
            raise ChatError("employee_not_found", "친구를 찾을 수 없어요", 404)
        if provider not in CHAT_PROVIDERS and provider not in RELAY_PROVIDERS:
            raise ChatError("no_chat_for_provider", "이 친구는 채팅 연동이 없어요")
        if (provider in RELAY_PROVIDERS and provider not in AGENT_LINK_PROVIDERS
                and employee_id not in self.state.crosswalk_targets):
            raise ChatError("relay_not_configured",
                            "이 친구는 공식 채팅 연동이 없어요. Crosswalk를 직접 연결하면 메시지를 보낼 수 있어요 (아니면 브리프 복사)")
        if mode == "resume" and not resume_ref:
            raise ChatError("resume_ref_required", "이어갈 세션을 골라 주세요")
        folder = self.check_folder(project_id, work_folder)
        conv = Conversation(project_id=project_id, employee_id=employee_id, provider=provider, work_folder=folder,
                            mode=mode, provider_session_ref=resume_ref if mode == "resume" else None,
                            choice=choice or ModelChoice())
        self._validate_choice(conv)
        self.state.conversations[conv.id] = conv
        self.state.messages[conv.id] = []
        self._mark(conv)
        return conv

    def _validate_choice(self, conv: Conversation) -> None:
        opts = drivers.model_options(conv.provider, self.state.codex_models)
        if conv.choice.model and not opts["model_select"]:
            raise ChatError("model_select_unsupported", opts.get("note", "모델 선택을 지원하지 않아요"))
        if conv.choice.effort and not opts["effort_select"]:
            raise ChatError("effort_select_unsupported", opts.get("note", "추론 강도 선택을 지원하지 않아요"))
        if conv.choice.effort and opts["models"]:
            allowed = {e for m in opts["models"] for e in m.get("efforts", [])}
            if allowed and conv.choice.effort not in allowed:
                raise ChatError("effort_not_offered", f"추론 강도는 {sorted(allowed)} 중에서 골라 주세요")

    def set_choice(self, conv_id: UUID, choice: ModelChoice) -> Conversation:
        conv = self._conv(conv_id)
        old = conv.choice
        conv.choice = choice
        try:
            self._validate_choice(conv)
        except ChatError:
            conv.choice = old
            raise
        self._mark(conv)
        return conv

    def _conv(self, conv_id: UUID) -> Conversation:
        c = self.state.conversations.get(conv_id)
        if not c:
            raise ChatError("conversation_not_found", "대화를 찾을 수 없어요", 404)
        return c

    # ------------------------------------------------------------ attachments
    def add_attachment(self, filename: str, mime: str, data_b64: str) -> Attachment:
        if mime not in MIME_OK:
            raise ChatError("mime_not_allowed", f"{mime} 파일은 첨부할 수 없어요")
        raw = base64.b64decode(data_b64, validate=True)
        if len(raw) > MAX_ATTACHMENT:
            raise ChatError("too_large", "첨부는 10MB까지예요")
        sha = hashlib.sha256(raw).hexdigest()
        safe = Path(filename).name.replace("..", "_")[:120] or "file"
        d = self.data_dir / "attachments"
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        path = d / f"{sha[:16]}-{safe}"
        path.write_bytes(raw)
        os.chmod(path, 0o600)
        a = Attachment(filename=safe, mime=mime, size=len(raw), sha256=sha,
                       kind="image" if mime.startswith("image/") else "file", stored_path=str(path))
        self.state.attachments[a.id] = a
        self._mark(a)
        return a

    # ------------------------------------------------------------ user actions → commands
    def _idem(self, action: UserAction) -> Optional[Any]:
        hit = self.state.actions_seen.get(action.client_action_id)
        if hit is None and self.db is not None:
            row = self.db.action_get(action.client_action_id)
            hit = row["result"] if row else None
        return hit

    def _remember(self, action: UserAction, out: Any) -> None:
        self.state.actions_seen[action.client_action_id] = out
        if self.db is not None:
            self.db.action_put(action.client_action_id, action.kind, None, action.session_ref,
                               _jsonable(out))

    def _queue(self, conv: Conversation, action: UserAction, command_type: str, payload: dict,
               run: Optional[Run] = None) -> QueuedCommand:
        ticket: Optional[Ticket] = None
        if command_type not in FREE_COMMANDS:
            ticket = self.gate.mint(action, command_type, str(conv.id), payload)
            self.gate.consume(ticket, command_type, str(conv.id), payload)  # server-side check; Runner checks again
        run = run or Run(conversation_id=conv.id, user_action_id=action.id, command_type=command_type)
        self.state.runs[run.id] = run
        q = QueuedCommand(id=uuid.uuid4().hex, run_id=str(run.id), conversation_id=str(conv.id),
                          provider=conv.provider.value, command_type=command_type, payload=payload,
                          ticket={**ticket.body(), "signature": ticket.signature} if ticket else None,
                          created_at=utcnow().isoformat())
        self.state.queue.append(q)
        self._mark(run)
        return q

    def _add(self, conv_id: UUID, **kw) -> ChatMessage:
        msgs = self.state.messages[conv_id]
        m = ChatMessage(conversation_id=conv_id, seq=(msgs[-1].seq if msgs else 0) + 1, **kw)
        msgs.append(m)
        conv = self.state.conversations[conv_id]
        conv.updated_at = utcnow()
        self._mark(m, conv)
        return m

    def send(self, action: UserAction, conv_id: UUID, text: str, attachment_ids: list[UUID]) -> dict:
        with self._lock:
            prior = self._idem(action)
            if prior:
                return prior
            conv = self._conv(conv_id)
            if not text.strip():
                raise ChatError("empty_message", "보낼 내용을 적어 주세요")
            if conv.status in ("queued", "running", "waiting_approval"):
                raise ChatError("busy", "지금 작업 중이에요. 추가 지시나 중단을 써 주세요", 409)
            atts = [self.state.attachments[a] for a in attachment_ids if a in self.state.attachments]
            if len(atts) != len(attachment_ids):
                raise ChatError("attachment_not_found", "첨부를 찾을 수 없어요", 404)
            if conv.provider in AGENT_LINK_PROVIDERS and conv.employee_id not in self.state.crosswalk_targets:
                if atts:
                    raise ChatError("agent_link_no_attachments", "피클에게는 글만 맡길 수 있어요 (파일은 아직 안 돼요)")
                return self.agent_link_send(action, conv_id, text)  # waits for Pickle; no model call now
            if conv.provider in RELAY_PROVIDERS:
                return self._send_relay(action, conv, text, atts)
            payload = self._start_payload(conv, text, atts)
            msg = self._add(conv.id, role="user", text=text, attachments=[a.id for a in atts], user_action_id=action.id)
            q = self._queue(conv, action, "start_turn", payload)
            msg.run_id = UUID(q.run_id)
            conv.status = "queued"
            conv.title = conv.title or _title(text)
            self._mark(msg, conv)
            out = {"message": msg, "run_id": q.run_id, "command_id": q.id}
            self._remember(action, out)
            return out

    def _start_payload(self, conv: Conversation, text: str, atts: list[Attachment]) -> dict:
        try:
            if conv.provider == ProviderKind.CODEX:
                eff = {m["id"]: m.get("efforts", []) for m in drivers.model_options(conv.provider, self.state.codex_models)["models"]} or None
                return drivers.codex_start_turn(conv, text, atts, model_efforts=eff)
            if conv.provider == ProviderKind.CLAUDE_CODE:
                return drivers.claude_start_turn(conv, text, atts, new_session_id=None if conv.provider_session_ref else str(conv.id))
            if conv.provider == ProviderKind.ANTIGRAVITY:
                return drivers.agy_start_turn(conv, text, atts)
        except drivers.UnsupportedOption as e:
            raise ChatError("unsupported_option", str(e))
        raise ChatError("no_chat_for_provider", "이 친구는 채팅 연동이 없어요")

    def _send_relay(self, action: UserAction, conv: Conversation, text: str, atts: list[Attachment]) -> dict:
        if atts:
            raise ChatError("relay_no_attachments", "Crosswalk로는 파일·이미지 보내기가 확인되지 않아 글만 보낼 수 있어요")
        target = self._relay_target(conv)
        brief = text.strip().splitlines()[0][:200]
        try:
            payload = self.relay.post_payload(target, brief=brief, body=text, idempotency_key=action.client_action_id)
        except ValueError as e:
            raise ChatError("relay_invalid", str(e))
        ticket = self.gate.mint(action, "start_turn", str(conv.id), payload)  # it can wake the friend's AI
        self.gate.consume(ticket, "start_turn", str(conv.id), payload)
        msg = self._add(conv.id, role="user", text=text, user_action_id=action.id)
        res = self._relay_call(target, lambda: self.relay.send(payload))
        target.last_sent_at = utcnow().isoformat()
        conv.provider_session_ref = conv.provider_session_ref or res.get("post_id")
        self._mark(conv)
        sysmsg = self._add(conv.id, role="system", text="Crosswalk에 보냈어요. 답은 '답장 확인'을 누를 때 가져와요 (자동 확인 없음).",
                           data={"post_id": res.get("post_id"), "relay": "crosswalk"})
        out = {"message": msg, "relay": {"post_id": res.get("post_id")}, "notice": sysmsg.text}
        self._remember(action, out)
        return out

    def _relay_target(self, conv: Conversation) -> CrosswalkTarget:
        if conv.provider not in RELAY_PROVIDERS:
            raise ChatError("not_relay", "Crosswalk로 연결된 대화가 아니에요")
        target = self.state.crosswalk_targets.get(conv.employee_id)
        if target is None:
            raise ChatError("relay_not_configured", "이 친구의 Crosswalk 대상(board·이름)을 먼저 저장해 주세요", 409)
        if not self.relay:
            raise ChatError("relay_not_connected", "작업실 서버에 Crosswalk 키가 아직 없어요 (화면 설정에서 저장)", 409)
        return target

    def _relay_call(self, target: CrosswalkTarget, fn):
        """One Crosswalk HTTP call. Records the error for the status card, never retries."""
        try:
            out = fn()
        except (OSError, ValueError, KeyError) as e:
            target.last_error, target.last_error_at = f"{type(e).__name__}: {str(e)[:200]}", utcnow().isoformat()
            raise ChatError("relay_failed", "Crosswalk에 연결하지 못했어요. 키·board 이름을 확인하고 다시 눌러 주세요", 502)
        target.last_error = None
        return out

    def assign_relay_task(self, action: UserAction, conv_id: UUID, title: str, note: str = "", wake: bool = True) -> dict:
        """User assigns a job on Crosswalk (`tasks add`). With wake on, the friend's agent may start
        now on its own subscription (a model cost on their side), so it needs a ticket like a send."""
        with self._lock:
            prior = self._idem(action)
            if prior:
                return prior
            conv = self._conv(conv_id)
            target = self._relay_target(conv)
            try:
                payload = self.relay.task_payload(target, title, note, wake)
            except ValueError as e:
                raise ChatError("relay_task_invalid", str(e))
            if wake:
                ticket = self.gate.mint(action, "start_turn", str(conv.id), payload)
                self.gate.consume(ticket, "start_turn", str(conv.id), payload)
            msg = self._add(conv.id, role="user", text=title.strip() + (f"\n\n{note}" if note else ""), user_action_id=action.id,
                            data={"relay": "crosswalk", "relay_task": True, "wake": wake})
            res = self._relay_call(target, lambda: self.relay.post_task(payload))
            target.last_task_at = target.last_sent_at = utcnow().isoformat()
            note_txt = ("업무를 배정했어요. 상대가 곧 볼 수 있어요." if wake
                        else "업무를 깨우지 않고 올려 두었어요. 상대가 다음에 확인할 때 가져가요.")
            sysmsg = self._add(conv.id, role="system", text=note_txt + " 결과는 '답장 확인'을 누를 때 가져와요.",
                               data={"relay": "crosswalk", "task_id": res.get("task_id"), "raw": res.get("raw_text")})
            out = {"message": msg, "relay": {"task_id": res.get("task_id")}, "notice": sysmsg.text}
            self._remember(action, out)
            return out

    def relay_status(self, employee_id: UUID) -> dict:
        """User pressed "상태 확인": one free read of the board's member list."""
        target = self.state.crosswalk_targets.get(employee_id)
        if target is None:
            raise ChatError("relay_not_configured", "이 친구의 Crosswalk 대상을 먼저 저장해 주세요", 409)
        if not self.relay:
            raise ChatError("relay_not_connected", "작업실 서버에 Crosswalk 키가 아직 없어요 (화면 설정에서 저장)", 409)
        if not target.crosswalk:
            raise ChatError("relay_needs_board", "상태 확인은 비공개 board(crosswalk)를 정했을 때만 돼요")
        res = self._relay_call(target, lambda: self.relay.members(target.crosswalk))
        target.status_text = (res.get("text") or "").strip()[:2000]
        target.status_checked_at = utcnow().isoformat()
        return self.relay_friend_view(employee_id)

    def relay_friend_view(self, employee_id: UUID) -> dict:
        t = self.state.crosswalk_targets.get(employee_id)
        name = self._name(employee_id)
        prov = self.employee_provider.get(employee_id)
        base = {"employee_id": str(employee_id), "name": name, "provider": prov.value if prov else None,
                "key_on_mac": self.relay is not None}
        if t is None:
            return {**base, "configured": False, "state": "not_configured", "agent_name": None, "crosswalk": None, "to": None,
                    "last_sent_at": None, "last_task_at": None, "last_reply_at": None, "last_checked_at": None,
                    "last_activity_at": None, "last_error": None, "status_text": None, "status_checked_at": None}
        if not self.relay:
            state = "no_key"
        elif t.last_error and (t.last_error_at or "") >= max(t.last_checked_at or "", t.last_sent_at or "", t.status_checked_at or ""):
            state = "error"
        elif t.last_checked_at or t.status_checked_at or t.last_sent_at:
            state = "ok"
        else:
            state = "ready"
        acts = [x for x in (t.last_sent_at, t.last_reply_at) if x]
        return {**base, "configured": True, "state": state, "agent_name": t.agent_name, "crosswalk": t.crosswalk,
                "to": t.to, "last_sent_at": t.last_sent_at, "last_task_at": t.last_task_at,
                "last_reply_at": t.last_reply_at, "last_checked_at": t.last_checked_at,
                "last_activity_at": max(acts) if acts else None, "last_error": t.last_error,
                "status_text": t.status_text, "status_checked_at": t.status_checked_at}

    def relay_friends(self) -> list[dict]:
        return [self.relay_friend_view(eid) for eid, p in self.employee_provider.items() if p in RELAY_PROVIDERS]

    def steer(self, action: UserAction, conv_id: UUID, text: str) -> dict:
        with self._lock:
            prior = self._idem(action)
            if prior:
                return prior
            conv = self._conv(conv_id)
            if conv.status not in ("running", "waiting_approval"):
                raise ChatError("not_running", "진행 중인 작업이 없어요. 새 메시지로 보내 주세요", 409)
            if conv.provider == ProviderKind.CODEX:
                payload = drivers.codex_steer(conv, text, self.state.active_turn.get(conv.id, ""))
            elif conv.provider == ProviderKind.CLAUDE_CODE:
                payload = drivers.claude_steer(conv, text)
            else:
                raise ChatError("steer_unsupported", "이 친구는 작업 중 추가 지시를 지원하지 않아요. 중단 후 다시 보내 주세요")
            msg = self._add(conv.id, role="user", text=text, user_action_id=action.id, data={"steer": True})
            q = self._queue(conv, action, "steer", payload)
            out = {"message": msg, "command_id": q.id}
            self._remember(action, out)
            return out

    def interrupt(self, action: UserAction, conv_id: UUID) -> dict:
        """Free: stops work, starts nothing."""
        with self._lock:
            conv = self._conv(conv_id)
            if conv.status not in ("queued", "running", "waiting_approval"):
                return {"status": conv.status, "note": "멈출 작업이 없어요"}
            if conv.provider == ProviderKind.CODEX:
                payload = drivers.codex_interrupt(conv, self.state.active_turn.get(conv.id))
            elif conv.provider == ProviderKind.CLAUDE_CODE:
                payload = drivers.claude_interrupt(conv)
            else:
                payload = drivers.agy_interrupt(conv)
            # anything still queued for this conversation is dropped before it can run
            waiting = any(c.conversation_id == str(conv.id) and c.command_type == "start_turn" for c in self.state.queue)
            self.state.queue = [c for c in self.state.queue
                                if not (c.conversation_id == str(conv.id) and c.command_type != "interrupt")]
            q = self._queue(conv, action, "interrupt", payload)
            if waiting:
                self._stop_here(conv, "Mac으로 가기 전에 취소했어요. 모델은 부르지 않았어요.")
            elif self.runner_at is not None and not self.runner_status()["online"]:
                self._stop_here(conv, "Mac의 Runner가 꺼져 있어서 여기서 먼저 멈춘 것으로 해 뒀어요.")
            return {"command_id": q.id, "status": "interrupt_sent"}

    def decide_approval(self, action: UserAction, conv_id: UUID, approval_key: str, decision: str) -> dict:
        with self._lock:
            prior = self._idem(action)
            if prior:
                return prior
            conv = self._conv(conv_id)
            ap = self.state.pending_approvals.get(approval_key)
            if not ap or ap["conversation_id"] != str(conv.id) or ap.get("decided"):
                raise ChatError("approval_not_pending", "이미 처리했거나 없는 승인이에요", 409)
            if conv.provider == ProviderKind.CODEX:
                if decision not in drivers.APPROVAL_DECISIONS:
                    raise ChatError("bad_decision", "approve / approve_session / deny 중 하나예요")
                payload = drivers.codex_approval(ap["request_id"], decision)
            elif conv.provider == ProviderKind.ANTIGRAVITY:
                if decision not in ap["options"]:
                    raise ChatError("bad_decision", f"선택지는 {ap['options']} 중 하나예요")
                payload = drivers.agy_approval(ap["request_id"], decision)
            else:
                if decision not in ap["options"]:
                    raise ChatError("bad_decision", f"선택지는 {ap['options']} 중 하나예요")
                payload = drivers.claude_approval(ap["request_id"], decision)
            ap["decided"] = decision
            self._add(conv.id, role="approval", text=f"승인 결정: {decision}", user_action_id=action.id,
                      data={"approval_key": approval_key, "decision": decision})
            # a deny still lets the agent continue its turn, so it is a model-cost command too
            q = self._queue(conv, action, "approval_response", payload)
            if not any(x["conversation_id"] == str(conv.id) and not x.get("decided") for x in self.state.pending_approvals.values()):
                conv.status = "running"
                self._mark(conv)
            out = {"command_id": q.id, "decision": decision}
            self._remember(action, out)
            return out

    # ------------------------------------------------------------ runner events → messages (never sends)
    def ingest_chat_events(self, conv_id: UUID, run_id: UUID, raw: Any) -> int:
        conv = self._conv(conv_id)
        run = self.state.runs.get(run_id)
        parse, events = stream.PARSERS[conv.provider.value], []
        for m in raw if isinstance(raw, list) else [raw]:
            events += stream.runner(m) if isinstance(m, dict) and "nyang_runner" in m else parse([m])
        with self._lock:
            for ev in events:
                self._apply(conv, run, ev)
        return len(events)

    def _apply(self, conv: Conversation, run: Optional[Run], ev: dict) -> None:
        k = ev["kind"]
        rid = run.id if run else None
        msgs = self.state.messages[conv.id]
        if k in ("run.failed", "run.interrupted") and conv.status not in BUSY:
            return  # its end is already on the screen (e.g. an error line followed by the failed turn)
        if k == "session.bound" and ev.get("ref"):
            conv.provider_session_ref = ev["ref"]
        elif k == "turn.started":
            conv.status = "running"
            if ev.get("turn_id"):
                self.state.active_turn[conv.id] = ev["turn_id"]
            if run:
                run.status = "running"
        elif k == "assistant.delta":
            last = msgs[-1] if msgs else None
            if last and last.role == "assistant" and last.streaming and last.run_id == rid:
                last.text += ev["text"]
            else:
                self._add(conv.id, role="assistant", text=ev["text"], streaming=True, run_id=rid)
        elif k == "assistant.message":
            last = msgs[-1] if msgs else None
            if last and last.role == "assistant" and last.streaming and last.run_id == rid:
                last.text, last.streaming = ev["text"] or last.text, False
            else:
                self._add(conv.id, role="assistant", text=ev["text"], run_id=rid)
        elif k in ("tool.started", "tool.completed"):
            self._add(conv.id, role="tool", text=str(ev.get("summary") or ev.get("tool") or ""), run_id=rid,
                      data={"phase": k.split(".")[1], "item_id": ev.get("item_id"), "status": ev.get("status")})
        elif k == "approval.requested":
            key = f"{conv.id}:{ev['request_id']}"
            self.state.pending_approvals[key] = {"conversation_id": str(conv.id), "request_id": ev["request_id"],
                                                 "options": ev.get("options", []), "decided": None}
            conv.status = "waiting_approval"
            if run:
                run.status = "waiting_approval"
            self._add(conv.id, role="approval", text=str(ev.get("reason") or ev.get("action") or "승인 필요"), run_id=rid,
                      data={"approval_key": key, "options": ev.get("options", []), "command": ev.get("command"),
                            **{x: ev[x] for x in ("detail", "why") if ev.get(x)},
                            "option_kinds": ev.get("option_kinds")})
        elif k == "progress.plan":
            self._add(conv.id, role="progress", text=str(ev.get("explanation") or ""), run_id=rid, data={"plan": ev.get("plan")})
        elif k == "artifact.diff":
            if run:
                run.artifacts.append({"type": "diff", "size": len(ev.get("diff", ""))})
            self._add(conv.id, role="artifact", text="변경 내용(diff)", run_id=rid, data={"diff": ev.get("diff", "")[:200000]})
        elif k in ("run.completed", "run.failed", "run.interrupted"):
            for m in msgs:
                if m.streaming:
                    m.streaming = False
                    self._mark(m)
            conv.status = {"run.completed": "idle", "run.failed": "failed", "run.interrupted": "interrupted"}[k]
            self.state.active_turn.pop(conv.id, None)
            if run:
                run.status = k.split(".")[1]  # type: ignore[assignment]
                run.ended_at = utcnow()
            self._close_approvals(conv)
            data = {k2: v for k2, v in ev.items() if k2 != "kind"}
            if k == "run.failed" and (help_text := stream.explain(conv.provider.value, str(ev.get("message") or ""))):
                data["help"] = help_text
            self._add(conv.id, role="system", text={"run.completed": "작업 끝", "run.failed": "작업 실패",
                                                    "run.interrupted": "작업 중단"}[k], run_id=rid, data=data)
        elif k == "notice":
            help_text = stream.explain(conv.provider.value, ev["message"])
            self._add(conv.id, role="system", text="방금 누른 동작을 하지 못했어요", run_id=rid,
                      data={"notice": True, "message": ev["message"], **({"help": help_text} if help_text else {})})
        if k in ("run.completed", "run.failed"):
            self._notify("done" if k == "run.completed" else "failed", conv)
        elif k == "approval.requested":
            self._notify("approval", conv)
        self._mark(conv, run, *msgs[-1:], *[m for m in msgs[-5:] if not m.streaming])
        # NOTE: no branch here ever calls send/_queue. Replies never trigger new prompts.

    def _close_approvals(self, conv: Conversation) -> None:
        """A question whose run has ended can't be answered any more: say so instead of leaving buttons."""
        for key, ap in self.state.pending_approvals.items():
            if ap["conversation_id"] == str(conv.id) and not ap.get("decided"):
                ap["decided"] = "expired"
                self._add(conv.id, role="approval", text="승인 결정: expired", data={"approval_key": key, "decision": "expired"})

    def _stop_here(self, conv: Conversation, text: str) -> None:
        """Unlock a conversation on the server's side when nothing on the Mac can report its end."""
        for m in self.state.messages[conv.id]:
            if m.streaming:
                m.streaming = False
                self._mark(m)
        for r in self.state.runs.values():
            if r.conversation_id == conv.id and r.ended_at is None:
                r.status, r.ended_at = "interrupted", utcnow()
                self._mark(r)
        conv.status = "interrupted"
        self.state.active_turn.pop(conv.id, None)
        self._close_approvals(conv)
        self._add(conv.id, role="system", text=text, data={"interrupted": True})

    # ------------------------------------------------------------ is the Mac there? (no model call)
    def runner_hello(self, chat: bool, clis: Optional[dict[str, bool]] = None) -> None:
        self.runner_at = utcnow()
        self.runner_chat = chat
        if clis is not None:
            self.runner_clis = {k: bool(v) for k, v in clis.items() if k in ("codex", "claude", "agy")}

    def runner_status(self) -> dict:
        at = self.runner_at
        online = at is not None and (utcnow() - at).total_seconds() < RUNNER_GONE_S
        return {"online": online, "chat": online and self.runner_chat, "seen_at": at.isoformat() if at else None,
                "clis": self.runner_clis if online else None}

    def _notify(self, kind: str, conv: Conversation) -> None:
        """A local note for the UI badge / macOS banner. Never a model call."""
        if not self.state.settings.get("notify_enabled", True):
            return
        name = self._name(conv.employee_id)
        title = {"done": f"{name}: 작업 끝", "failed": f"{name}: 작업 실패", "approval": f"{name}: 승인 필요"}[kind]
        body = {"done": "결과를 확인해 주세요", "failed": "무슨 일이 있었는지 확인해 주세요",
                "approval": "냥's 작업실에서 허용·거절을 골라 주세요"}[kind]
        if self.state.settings.get("notify_preview"):
            last = next((m for m in reversed(self.state.messages[conv.id]) if m.role in ("assistant", "approval")), None)
            if last and last.text:
                body = last.text.strip().replace("\n", " ")[:80]
        n = Notification(seq=(self.state.notifications[-1].seq + 1) if self.state.notifications else 1, kind=kind,
                         conversation_id=conv.id, employee_id=conv.employee_id, title=title, body=body)
        self.state.notifications.append(n)
        self._mark(n)

    def check_relay_replies(self, conv_id: UUID, since: Optional[str] = None) -> dict:
        """User pressed "답장 확인". Plain Crosswalk reads (new posts with peek, task list): no AI
        runs on either side. Only text Studio hasn't shown yet is added."""
        conv = self._conv(conv_id)
        target = self._relay_target(conv)
        board = target.crosswalk or "inbox"
        res = self._relay_call(target, lambda: self.relay.check_replies(board, since or target.last_checked_at))
        tasks = self._relay_call(target, lambda: self.relay.list_tasks(board)) if target.crosswalk else {}
        now = utcnow().isoformat()
        seen = set(self.db.kv_get(f"relay_seen:{conv.id}", []) if self.db else getattr(self, "_relay_seen", {}).get(conv.id, []))
        added = 0
        for kind, raw in (("posts", res.get("text")), ("tasks", (tasks or {}).get("text"))):
            text = (raw or "").strip()
            if not text:
                continue
            h = hashlib.sha256(text.encode()).hexdigest()[:16]
            if h in seen:
                continue
            seen.add(h)
            role = "assistant" if kind == "posts" else "progress"
            self._add(conv.id, role=role, text=text[:20000], data={"relay": "crosswalk", "raw": True, "part": kind})
            added += 1
            if kind == "posts":
                target.last_reply_at = now
        target.last_checked_at = now
        keep = sorted(seen)[-200:]
        if self.db is not None:
            self.db.kv_set(f"relay_seen:{conv.id}", keep)
        else:
            self.__dict__.setdefault("_relay_seen", {})[conv.id] = keep
        if added and any(m.data.get("part") == "posts" for m in self.state.messages[conv.id][-added:]):
            self._notify("done", conv)
        return {"checked": True, "new_text": added > 0, "friend": self.relay_friend_view(conv.employee_id)}

    # ------------------------------------------------------------ meetings (user addresses each AI)
    def create_meeting(self, project_id: UUID, topic: str, participants: list[UUID]) -> Meeting:
        if not 2 <= len(participants) <= MAX_MEETING_PARTICIPANTS:
            raise ChatError("meeting_size", f"회의에는 2~{MAX_MEETING_PARTICIPANTS}명이 참여해요")
        for c in participants:
            if self._conv(c).project_id != project_id:
                raise ChatError("meeting_project_mismatch", "같은 프로젝트의 대화만 회의에 넣을 수 있어요")
        m = Meeting(project_id=project_id, topic=topic, participants=participants)
        self.state.meetings[m.id] = m
        for c in participants:
            self.state.conversations[c].meeting_id = m.id
            self._mark(self.state.conversations[c])
        self._mark(m)
        return m

    def meeting_send(self, action: UserAction, meeting_id: UUID, text: str, to: list[UUID]) -> dict:
        """One call per AI the user addressed in this message. Nobody else is called."""
        mt = self.state.meetings.get(meeting_id)
        if not mt:
            raise ChatError("meeting_not_found", "회의를 찾을 수 없어요", 404)
        if not to or any(c not in mt.participants for c in to):
            raise ChatError("meeting_bad_recipients", "이 회의 참여자에게만 보낼 수 있어요")
        prior = self._idem(action)
        if prior:
            return prior
        busy = [c for c in to if self._conv(c).status in ("queued", "running", "waiting_approval")]
        if busy:
            raise ChatError("busy", "작업 중인 참여자가 있어요. 끝난 뒤 보내 주세요", 409)
        sent = []
        for c in to:
            sub = action.model_copy(update={"id": uuid.uuid4(), "client_action_id": f"{action.client_action_id}:{c}"})
            sent.append(self.send(sub, c, f"[회의: {mt.topic}]\n{text}", [])["run_id"])
        out = {"meeting_id": str(mt.id), "runs": sent}
        self._remember(action, out)
        return out

    def meeting_relay(self, action: UserAction, meeting_id: UUID, message_id: UUID, to: list[UUID],
                      note: str = "") -> dict:
        """User passes one AI's reply to others. Only on the user's click."""
        mt = self.state.meetings.get(meeting_id)
        if not mt:
            raise ChatError("meeting_not_found", "회의를 찾을 수 없어요", 404)
        src = self._find_message(message_id)
        if src.conversation_id not in mt.participants or src.role != "assistant":
            raise ChatError("relay_bad_source", "회의 참여자의 답변만 전달할 수 있어요")
        who = self._name(self._conv(src.conversation_id).employee_id)
        text = f"{who}의 답변을 전달해요{(' — ' + note) if note else ''}:\n\n{src.text}"
        return self.meeting_send(action, meeting_id, text, [c for c in to if c != src.conversation_id])

    def _find_message(self, mid: UUID) -> ChatMessage:
        for ms in self.state.messages.values():
            for m in ms:
                if m.id == mid:
                    return m
        raise ChatError("message_not_found", "메시지를 찾을 수 없어요", 404)

    def _name(self, employee_id: UUID) -> str:
        return getattr(self, "employee_names", {}).get(employee_id, "친구")

    # ------------------------------------------------------------ handoff / review (draft is free)
    def draft_handoff(self, *, kind: str, from_conv: UUID, to_conv: UUID, goal: str, note: str,
                      include_message_ids: list[UUID]) -> Handoff:
        a, b = self._conv(from_conv), self._conv(to_conv)
        if a.project_id != b.project_id:
            raise ChatError("handoff_project_mismatch", "같은 프로젝트 안에서만 넘길 수 있어요")
        picked = [self._find_message(m) for m in include_message_ids]
        if any(m.conversation_id != from_conv for m in picked):
            raise ChatError("handoff_bad_messages", "보내는 쪽 대화의 메시지만 넣을 수 있어요")
        diffs = [m for m in self.state.messages[from_conv] if m.role == "artifact"]
        lines = [f"[{'검수 요청' if kind == 'review' else '업무 인수인계'}] {self._name(a.employee_id)} → {self._name(b.employee_id)}",
                 f"목표: {goal}", f"작업 폴더: {a.work_folder}"]
        if note:
            lines.append(f"메모: {note}")
        for m in picked:
            lines.append(f"\n--- {m.role} #{m.seq} ---\n{m.text[:4000]}")
        if diffs:
            lines.append(f"\n--- 최근 변경 내용 ---\n{diffs[-1].data.get('diff', '')[:8000]}")
        if kind == "review":
            lines.append("\n검수 기준: 버그·누락·테스트 여부를 확인하고, 통과/수정 필요 중 하나로 답해 주세요.")
        h = Handoff(project_id=a.project_id, kind=kind, from_conversation_id=from_conv, to_conversation_id=to_conv,
                    goal=goal, note=note, include_message_ids=include_message_ids, package_text="\n".join(lines))
        self.state.handoffs[h.id] = h
        self._mark(h)
        return h

    def send_handoff(self, action: UserAction, handoff_id: UUID) -> dict:
        h = self.state.handoffs.get(handoff_id)
        if not h:
            raise ChatError("handoff_not_found", "인수인계를 찾을 수 없어요", 404)
        if h.status != "draft":
            raise ChatError("handoff_already_sent", "이미 보냈어요", 409)
        out = self.send(action, h.to_conversation_id, h.package_text, [])
        h.status = "sent"
        self._mark(h)
        return {**out, "handoff_id": str(h.id)}

    # ------------------------------------------------------------ history
    def history(self, project_id: UUID) -> dict:
        if project_id not in self.state.projects:
            raise ChatError("project_not_found", "프로젝트가 없어요", 404)
        convs = [c for c in self.state.conversations.values() if c.project_id == project_id]
        return {
            "project": self.state.projects[project_id],
            "conversations": [{"conversation": c, "message_count": len(self.state.messages[c.id]),
                               "runs": [r for r in self.state.runs.values() if r.conversation_id == c.id]}
                              for c in sorted(convs, key=lambda c: c.updated_at, reverse=True)],
            "meetings": [m for m in self.state.meetings.values() if m.project_id == project_id],
            "handoffs": [h for h in self.state.handoffs.values() if h.project_id == project_id],
        }

    # ------------------------------------------------------------ runner side
    def take_commands(self, limit: int = 20) -> list[QueuedCommand]:
        with self._lock:
            out, self.state.queue = self.state.queue[:limit], self.state.queue[limit:]
            return out

    # ------------------------------------------------------------ settings (no model call)
    def set_model_calls(self, enabled: bool) -> dict:
        with self._lock:
            self.gate.model_calls_enabled = enabled
            if not enabled:
                self.state.queue = [c for c in self.state.queue if c.command_type == "interrupt"]
            return {"enabled": enabled}

    def emergency_stop(self, action: UserAction) -> dict:
        with self._lock:
            self.gate.model_calls_enabled = False
            dropped = len([c for c in self.state.queue if c.command_type not in FREE_COMMANDS])
            running = [c for c in self.state.conversations.values() if c.status in BUSY]
            for c in running:
                self.interrupt(action.model_copy(update={"client_action_id": f"{action.client_action_id}:{c.id}"}), c.id)
            self.state.queue = [c for c in self.state.queue if c.command_type in FREE_COMMANDS]
            return {"enabled": False, "dropped_commands": dropped, "interrupts_sent": len(running)}

    def update_settings(self, **changes: Any) -> dict:
        for k, v in changes.items():
            if k not in DEFAULT_SETTINGS or not isinstance(v, bool):
                raise ChatError("bad_setting", f"{k}: 바꿀 수 없는 설정이에요")
            self.state.settings[k] = v
        return dict(self.state.settings)

    def set_crosswalk_target(self, employee_id: UUID, target: CrosswalkTarget) -> None:
        self.state.crosswalk_targets[employee_id] = target

    def set_codex_models(self, models: list[dict]) -> int:
        self.state.codex_models = models
        return len(models)

    # ------------------------------------------------------------ delete / export (no model call)
    def delete_conversation(self, conv_id: UUID) -> dict:
        with self._lock:
            conv = self._conv(conv_id)
            if conv.status in BUSY:
                raise ChatError("busy", "작업 중인 대화는 먼저 중단해 주세요", 409)
            n = len(self.state.messages.pop(conv_id, []))
            self.state.conversations.pop(conv_id)
            runs = [r for r in self.state.runs.values() if r.conversation_id == conv_id]
            for r in runs:
                self.state.runs.pop(r.id)
            self.state.notifications = [x for x in self.state.notifications if x.conversation_id != conv_id]
            if self.db is not None:
                with self.db.tx():
                    self.db.delete("conversations", str(conv_id))
                    for t in ("messages", "runs", "notifications", "worktrees"):
                        self.db.delete_children(t, str(conv_id))
            return {"deleted": str(conv_id), "messages": n}

    def export_project(self, project_id: UUID) -> dict:
        h = self.history(project_id)
        convs = [x["conversation"] for x in h["conversations"]]
        return {"format": "nyang-studio-export/1", "exported_at": utcnow().isoformat(),
                "project": h["project"].model_dump(mode="json"),
                "conversations": [{"conversation": c.model_dump(mode="json"),
                                   "messages": [m.model_dump(mode="json") for m in self.state.messages[c.id]]}
                                  for c in convs],
                "meetings": [m.model_dump(mode="json") for m in h["meetings"]],
                "handoffs": [x.model_dump(mode="json") for x in h["handoffs"]]}

    # ------------------------------------------------------------ notifications (no model call)
    def list_notifications(self, after_seq: int = 0, unread_only: bool = False) -> list[Notification]:
        self.sync_agent_link()
        return [n for n in self.state.notifications if n.seq > after_seq and (not unread_only or not n.read)]

    def mark_read(self, up_to_seq: int) -> int:
        k = 0
        for n in self.state.notifications:
            if n.seq <= up_to_seq and not n.read:
                n.read = True
                self._mark(n)
                k += 1
        return k

    # ------------------------------------------------------------ local commands (signed, free)
    def _queue_local(self, action: UserAction, ref: str, provider: str, command_type: str, payload: dict) -> QueuedCommand:
        assert command_type in LOCAL_COMMANDS
        t = self.gate.mint_local(action, command_type, ref, payload)
        q = QueuedCommand(id=uuid.uuid4().hex, run_id="", conversation_id=ref, provider=provider,
                          command_type=command_type, payload=payload,
                          ticket={**t.body(), "signature": t.signature}, created_at=utcnow().isoformat())
        self.state.queue.append(q)
        return q

    # ------------------------------------------------------------ import existing conversations
    def request_import(self, action: UserAction, *, project_id: UUID, employee_id: UUID, op: str,
                       source_ref: Optional[str] = None, work_folder: Optional[str] = None) -> ImportRequest:
        """User pressed "기존 대화 목록" / "가져오기". The Runner reads; no model runs."""
        with self._lock:
            prior = self._idem(action)
            if prior:
                return self.state.imports[UUID(prior["import_id"])]
            provider = self.employee_provider.get(employee_id)
            if provider is None:
                raise ChatError("employee_not_found", "친구를 찾을 수 없어요", 404)
            pr = self.state.projects.get(project_id)
            if not pr:
                raise ChatError("project_not_found", "프로젝트가 없어요", 404)
            folder = self.check_folder(project_id, work_folder or pr.roots[0])
            if op not in ("list", "read"):
                raise ChatError("bad_op", "list 또는 read예요")
            if op == "read" and not source_ref:
                raise ChatError("source_ref_required", "가져올 대화를 골라 주세요")
            req = ImportRequest(project_id=project_id, employee_id=employee_id, provider=provider,
                                op=op, source_ref=source_ref, work_folder=folder)
            if provider == ProviderKind.CODEX:
                if op == "list":
                    payload = {"transport": "codex_read", "steps": [{"method": "thread/list", "params": {"limit": 50}}]}
                else:
                    if not importers.CODEX_THREAD_ID.match(source_ref or ""):
                        raise ChatError("bad_ref", "Codex 스레드 id 모양이 아니에요")
                    payload = {"transport": "codex_read",
                               "steps": [{"method": "thread/read", "params": {"threadId": source_ref, "includeTurns": True}}]}
            elif provider == ProviderKind.CLAUDE_CODE:
                if op == "read" and not importers.CLAUDE_SESSION_ID.match(source_ref or ""):
                    raise ChatError("bad_ref", "Claude Code 세션 id 모양이 아니에요")
                payload = {"transport": "claude_transcripts", "op": op, "session_id": source_ref}
            elif provider == ProviderKind.ANTIGRAVITY:
                if op == "read":
                    raise ChatError("import_unsupported",
                                    "Antigravity 대화 내용 가져오기는 출력 형식이 확인되지 않아 아직 없어요. 목록 보기나 직접 붙여넣기를 써 주세요")
                payload = {"transport": "agy_cli", "argv": ["agy", "conversations", "list"]}
            else:
                raise ChatError("import_manual_only", "이 친구는 공식 대화 읽기 경로가 없어요. 내보내기 파일이나 붙여넣기로 가져와 주세요")
            q = self._queue_local(action, str(req.id), provider.value, f"import_{op}", payload)
            req.command_id = q.id
            self.state.imports[req.id] = req
            self._mark(req)
            self._remember(action, {"import_id": str(req.id)})
            return req

    def import_manual(self, *, project_id: UUID, employee_id: UUID, fmt: str, content: str, index: int = 0,
                      work_folder: Optional[str] = None) -> Conversation:
        if len(content.encode()) > 20 * 1024 * 1024:
            raise ChatError("too_large", "가져오기 파일은 20MB까지예요")
        if employee_id not in self.employee_provider:
            raise ChatError("employee_not_found", "친구를 찾을 수 없어요", 404)
        pr = self.state.projects.get(project_id)
        if not pr:
            raise ChatError("project_not_found", "프로젝트가 없어요", 404)
        try:
            title, msgs = importers.manual_messages(fmt, content, index)
        except importers.ImportFormatError as e:
            raise ChatError("import_format", str(e))
        return self._make_imported(project_id, employee_id, self.check_folder(project_id, work_folder or pr.roots[0]),
                                   title, msgs, source={"kind": "manual", "format": fmt}, resume_ref=None)

    def preview_manual(self, fmt: str, content: str) -> list[dict]:
        try:
            return importers.detect_and_list(fmt, content)
        except importers.ImportFormatError as e:
            raise ChatError("import_format", str(e))

    def _make_imported(self, project_id: UUID, employee_id: UUID, folder: str, title: str, msgs: list[dict],
                       source: dict, resume_ref: Optional[str]) -> Conversation:
        provider = self.employee_provider[employee_id]
        conv = Conversation(project_id=project_id, employee_id=employee_id, provider=provider, work_folder=folder,
                            mode="resume" if resume_ref else "imported", provider_session_ref=resume_ref)
        self.state.conversations[conv.id] = conv
        self.state.messages[conv.id] = []
        self._mark(conv)
        note = ("이어서 보내면 같은 세션에서 계속해요 (보낼 때만 한도를 써요)" if resume_ref
                else "기록용으로 가져왔어요. 이어서 보내면 새 세션으로 시작해요")
        self._add(conv.id, role="system", text=f"가져온 대화: {title}. {note}", data={"imported": True, "source": source})
        for m in msgs[:importers.MAX_IMPORT_MESSAGES]:
            self._add(conv.id, role=m["role"], text=m["text"], data={**m.get("data", {}), "imported": True})
        return conv

    # ------------------------------------------------------------ worktrees (signed, free, user click)
    def request_worktree(self, action: UserAction, conv_id: UUID) -> Worktree:
        with self._lock:
            prior = self._idem(action)
            if prior:
                return self.state.worktrees[UUID(prior["worktree_id"])]
            conv = self._conv(conv_id)
            if conv.provider not in CHAT_PROVIDERS:
                raise ChatError("worktree_unsupported", "코딩 친구 대화에서만 쓸 수 있어요")
            if conv.status in BUSY:
                raise ChatError("busy", "작업이 끝난 뒤 만들어 주세요", 409)
            if any(w.conversation_id == conv_id and w.status in ("requested", "ready") for w in self.state.worktrees.values()):
                raise ChatError("worktree_exists", "이 대화에는 이미 작업 공간이 있어요", 409)
            short = conv.id.hex[:8]
            wt = Worktree(conversation_id=conv.id, project_id=conv.project_id, repo=conv.work_folder,
                          branch=f"nyang/{short}", previous_work_folder=conv.work_folder)
            payload = {"transport": "git", "op": "worktree_add", "repo": conv.work_folder, "name": short,
                       "branch": wt.branch, "base": "HEAD"}
            wt.command_id = self._queue_local(action, str(conv.id), conv.provider.value, "worktree_add", payload).id
            self.state.worktrees[wt.id] = wt
            self._mark(wt)
            self._remember(action, {"worktree_id": str(wt.id)})
            return wt

    def request_worktree_op(self, action: UserAction, wt_id: UUID, op: str) -> dict:
        with self._lock:
            wt = self.state.worktrees.get(wt_id)
            if not wt or wt.status != "ready":
                raise ChatError("worktree_not_ready", "준비된 작업 공간이 없어요", 409)
            conv = self._conv(wt.conversation_id)
            if op == "remove" and conv.status in BUSY:
                raise ChatError("busy", "작업이 끝난 뒤 정리해 주세요", 409)
            payload = {"transport": "git", "op": f"worktree_{op}", "repo": wt.repo, "path": wt.path,
                       "base_sha": wt.base_sha}
            q = self._queue_local(action, str(conv.id), conv.provider.value, f"worktree_{op}", payload)
            wt.command_id = q.id
            self._mark(wt)
            return {"command_id": q.id}

    # ------------------------------------------------------------ runner results for local commands
    def ingest_local_result(self, command_id: str, ok: bool, data: Any = None, error: Optional[str] = None) -> dict:
        with self._lock:
            for req in self.state.imports.values():
                if req.command_id == command_id and req.status == "queued":
                    return self._import_result(req, ok, data, error)
            for wt in self.state.worktrees.values():
                if wt.command_id == command_id:
                    return self._worktree_result(wt, ok, data or {}, error)
            raise ChatError("unknown_command", "모르는 명령 결과예요", 404)

    def _import_result(self, req: ImportRequest, ok: bool, data: Any, error: Optional[str]) -> dict:
        self._mark(req)
        if not ok:
            req.status, req.error = "failed", (error or "실패")[:500]
            return {"status": req.status}
        try:
            if req.provider == ProviderKind.CODEX:
                res = (data or {}).get("result") or {}
                if req.op == "list":
                    req.rows = importers.codex_thread_rows(res)
                else:
                    thread = res.get("thread") or {}
                    msgs = importers.codex_thread_messages(thread)
                    title = (thread.get("name") or thread.get("preview") or "Codex 대화")[:80]
                    req.conversation_id = self._make_imported(req.project_id, req.employee_id, req.work_folder or "",
                                                              title, msgs, {"kind": "codex", "thread": req.source_ref},
                                                              resume_ref=req.source_ref).id
            elif req.provider == ProviderKind.CLAUDE_CODE:
                if req.op == "list":
                    req.rows = importers.claude_rows((data or {}).get("rows") or [])
                else:
                    msgs = importers.claude_transcript_messages((data or {}).get("lines") or [])
                    title = next((m["text"][:60] for m in msgs if m["role"] == "user"), "Claude Code 대화")
                    req.conversation_id = self._make_imported(req.project_id, req.employee_id, req.work_folder or "",
                                                              title, msgs, {"kind": "claude_code", "session": req.source_ref},
                                                              resume_ref=req.source_ref).id
            elif req.provider == ProviderKind.ANTIGRAVITY:
                req.raw_text = str((data or {}).get("stdout") or "")[:20000]
        except (TypeError, AttributeError, KeyError) as e:
            req.status, req.error = "failed", f"모양이 예상과 달라요: {type(e).__name__}"
            return {"status": req.status}
        req.status = "done"
        return {"status": "done", "rows": len(req.rows), "conversation_id": str(req.conversation_id) if req.conversation_id else None}

    def _worktree_result(self, wt: Worktree, ok: bool, data: dict, error: Optional[str]) -> dict:
        conv = self.state.conversations.get(wt.conversation_id)
        pr = self.state.projects.get(wt.project_id)
        self._mark(wt)
        op = data.get("op") or ("worktree_add" if wt.status == "requested" else "")
        if not ok:
            if wt.status == "requested":
                wt.status = "failed"
            wt.error = (error or "실패")[:500]
            if conv:
                self._add(conv.id, role="system", text=f"작업 공간 명령 실패: {wt.error}", data={"worktree_id": str(wt.id)})
            return {"status": wt.status}
        if op == "worktree_add" and wt.status == "requested":
            path = str(data.get("path") or "")
            if not path.startswith("/") or not re.fullmatch(r"[0-9a-f]{40}", str(data.get("base_sha", ""))):
                wt.status, wt.error = "failed", "Runner가 보낸 결과 모양이 이상해요"
                return {"status": wt.status}
            wt.path, wt.base_sha, wt.status = path, data["base_sha"], "ready"
            if pr and path not in pr.worktree_roots:
                pr.worktree_roots.append(path)
                self._mark(pr)
            if conv:
                conv.work_folder = path
                self._add(conv.id, role="system", text=f"작업 공간을 만들었어요 ({wt.branch}). 이제 이 대화의 수정은 여기서만 해요.",
                          data={"worktree_id": str(wt.id), "path": path, "base_sha": wt.base_sha})
        elif op == "worktree_diff" and conv:
            self._add(conv.id, role="artifact", text="작업 공간 변경 내용(diff)",
                      data={"diff": str(data.get("diff", ""))[:200000], "worktree_id": str(wt.id)})
        elif op == "worktree_remove":
            wt.status = "removed"
            if pr and wt.path in pr.worktree_roots:
                pr.worktree_roots.remove(wt.path)
                self._mark(pr)
            if conv:
                conv.work_folder = wt.previous_work_folder
                self._add(conv.id, role="system",
                          text=f"작업 공간을 정리했어요. 브랜치 {wt.branch}는 남아 있어요. 합칠 때는 직접 실행해 주세요: "
                               f"git -C {wt.repo} merge --no-ff {wt.branch}",
                          data={"worktree_id": str(wt.id), "merge_hint": f"git -C {wt.repo} merge --no-ff {wt.branch}"})
        return {"status": wt.status}

    # ------------------------------------------------------------ agent link (Pickle calls us; nothing calls Pickle)
    def agent_link_send(self, action: UserAction, conv_id: UUID, text: str) -> dict:
        """User hands a task to Pickle through Studio's agent link. Nothing runs now: Pickle
        picks it up when the user next asks Pickle to check Studio."""
        with self._lock:
            prior = self._idem(action)
            if prior:
                return prior
            if self.db is None:
                raise ChatError("agent_link_live_only", "에이전트 연결은 실제 작업실에서만 써요")
            if not self.state.settings.get("agent_link_enabled"):
                raise ChatError("agent_link_off", "설정에서 '에이전트 연결 켜기'를 먼저 켜 주세요", 409)
            conv = self._conv(conv_id)
            if conv.provider not in RELAY_PROVIDERS:
                raise ChatError("agent_link_wrong_friend", "에이전트 연결은 피클 같은 수동 친구에게만 써요")
            if not self.db.q("SELECT 1 FROM agent_tokens WHERE employee_id=? AND revoked_at IS NULL "
                                        "AND expires_at > ?", (str(conv.employee_id), utcnow().isoformat())).fetchone():
                raise ChatError("agent_link_no_token", "이 친구용 연결 키가 없어요. 설정에서 키를 만들어 주세요", 409)
            text = text.strip()
            if not text:
                raise ChatError("empty_message", "맡길 일을 적어 주세요")
            task_id = uuid.uuid4().hex[:12]
            now = utcnow().isoformat()
            agent = conv.provider.value
            with self.db.tx():
                self.db.q("INSERT INTO agent_tasks(id, agent, employee_id, conversation_id, title, body, status, "
                                     "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                                     (task_id, agent, str(conv.employee_id), str(conv.id), text.splitlines()[0][:120],
                                      text[:20000], "waiting", now, now))
            msg = self._add(conv.id, role="user", text=text, user_action_id=action.id, data={"agent_task_id": task_id})
            note = self._add(conv.id, role="system",
                             text="맡길 일을 올려 두었어요. 피클 앱에서 \"냥's 작업실 확인해 줘\"라고 하면 가져가요. "
                                  "바깥에서 피클을 바로 깨우는 공식 방법은 없어요.", data={"agent_task_id": task_id})
            out = {"message": msg, "agent_task_id": task_id, "notice": note.text}
            self._remember(action, out)
            return out

    def sync_agent_link(self) -> int:
        """Apply what Pickle reported (written by the agent-link process). Local DB read only."""
        if self.db is None:
            return 0
        with self._lock:
            rows = list(self.db.q(
                "SELECT e.seq, e.task_id, e.kind, e.text, t.conversation_id, t.status FROM agent_events e "
                "JOIN agent_tasks t ON t.id = e.task_id WHERE e.applied = 0 ORDER BY e.seq"))
            if not rows:
                return 0
            depth_owner = self._depth == 0
            self._depth += 1
            try:
                for seq, task_id, kind, text, conv_id, tstatus in rows:
                    cid = UUID(conv_id)
                    conv = self.state.conversations.get(cid)
                    if conv is not None:
                        if kind == "result":
                            self._add(cid, role="assistant", text=text, data={"agent_task_id": task_id, "via": "agent_link"})
                            conv.status = "idle"
                            self._notify("done", conv)
                        elif kind == "status":
                            self._add(cid, role="progress", text=text, data={"agent_task_id": task_id, "via": "agent_link"})
                            if text.startswith("needs_owner"):
                                self._notify("approval", conv)
                    self.db.q("UPDATE agent_events SET applied=1 WHERE seq=?", (seq,))
            finally:
                self._depth -= 1
                if depth_owner:
                    self._flush()
            return len(rows)

    def agent_tasks(self, conv_id: UUID) -> list[dict]:
        if self.db is None:
            return []
        cols = ("id", "title", "status", "status_note", "created_at", "updated_at")
        return [dict(zip(cols, r)) for r in self.db.q(
            f"SELECT {', '.join(cols)} FROM agent_tasks WHERE conversation_id=? ORDER BY created_at DESC", (str(conv_id),))]


def _jsonable(v: Any) -> Any:
    if hasattr(v, "model_dump"):
        return v.model_dump(mode="json")
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, UUID):
        return str(v)
    return v


for _name in ("add_project", "add_root", "create_conversation", "set_choice", "add_attachment", "send", "steer", "interrupt",
              "decide_approval", "ingest_chat_events", "check_relay_replies", "create_meeting", "meeting_send",
              "meeting_relay", "draft_handoff", "send_handoff", "take_commands", "set_model_calls", "emergency_stop",
              "update_settings", "set_crosswalk_target", "set_codex_models", "mark_read", "assign_relay_task", "relay_status", "request_import",
              "import_manual", "request_worktree", "request_worktree_op", "ingest_local_result", "agent_link_send"):
    setattr(ChatService, _name, persists(getattr(ChatService, _name)))
