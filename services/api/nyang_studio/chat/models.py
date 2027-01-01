from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from ..domain.models import ProviderKind, utcnow

ChatProvider = Literal["codex", "claude_code", "antigravity"]
CHAT_PROVIDERS = (ProviderKind.CODEX, ProviderKind.CLAUDE_CODE, ProviderKind.ANTIGRAVITY)


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Project(_M):
    id: UUID = Field(default_factory=uuid4)
    name: str
    roots: list[str] = Field(..., description="Absolute folders the user registered; work folders must be inside one")
    worktree_roots: list[str] = Field(default_factory=list, description="Worktrees the Runner made for this project (allowed too)")
    created_at: datetime = Field(default_factory=utcnow)


class ModelChoice(_M):
    model: Optional[str] = None
    effort: Optional[str] = None


class Conversation(_M):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    employee_id: UUID
    provider: ProviderKind
    work_folder: str
    mode: Literal["new", "resume", "imported"] = "new"
    provider_session_ref: Optional[str] = Field(None, description="Thread / session id once known")
    choice: ModelChoice = Field(default_factory=ModelChoice)
    title: Optional[str] = None  # first line of the first message
    status: Literal["idle", "queued", "running", "waiting_approval", "interrupted", "failed"] = "idle"
    meeting_id: Optional[UUID] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Attachment(_M):
    id: UUID = Field(default_factory=uuid4)
    filename: str
    mime: str
    size: int
    sha256: str
    kind: Literal["image", "file"]
    stored_path: str
    created_at: datetime = Field(default_factory=utcnow)


class ChatMessage(_M):
    id: UUID = Field(default_factory=uuid4)
    conversation_id: UUID
    seq: int = 0
    role: Literal["user", "assistant", "tool", "approval", "progress", "artifact", "system"]
    text: str = ""
    attachments: list[UUID] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)
    streaming: bool = False
    user_action_id: Optional[UUID] = None
    run_id: Optional[UUID] = None
    created_at: datetime = Field(default_factory=utcnow)


UserActionKind = Literal["send", "steer", "interrupt", "approve", "meeting_send", "meeting_relay",
                         "handoff_send", "settings", "relay_check", "import", "worktree", "delete"]
COSTS_MODEL_TURN = {"send", "steer", "approve", "meeting_send", "meeting_relay", "handoff_send"}


class UserAction(_M):
    """Something the user clicked or typed. Only route handlers create these, from a request
    that carries the X-Nyang-User-Action header the UI sets per click."""
    id: UUID = Field(default_factory=uuid4)
    kind: UserActionKind
    client_action_id: str
    origin: Literal["user_request"]
    conversation_id: Optional[UUID] = None
    session_ref: Optional[str] = Field(None, description="Which paired UI session clicked (hash prefix, for the audit log)")
    created_at: datetime = Field(default_factory=utcnow)


class Run(_M):
    id: UUID = Field(default_factory=uuid4)
    conversation_id: UUID
    user_action_id: UUID
    command_type: str
    status: Literal["queued", "running", "waiting_approval", "completed", "failed", "interrupted"] = "queued"
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: Optional[datetime] = None
    artifacts: list[dict[str, Any]] = Field(default_factory=list)


class Meeting(_M):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    topic: str
    participants: list[UUID] = Field(..., description="Conversation ids, one per AI friend")
    created_at: datetime = Field(default_factory=utcnow)


class Handoff(_M):
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    kind: Literal["handoff", "review"]
    from_conversation_id: UUID
    to_conversation_id: UUID
    goal: str
    note: str = ""
    include_message_ids: list[UUID] = Field(default_factory=list)
    package_text: str = ""
    status: Literal["draft", "sent", "replied"] = "draft"
    created_at: datetime = Field(default_factory=utcnow)


class Notification(_M):
    """Made when a run ends or an approval is needed. Never makes a model call. The Mac
    Runner shows it as a macOS banner only if started with --notify."""
    id: UUID = Field(default_factory=uuid4)
    seq: int
    kind: Literal["done", "failed", "approval"]
    conversation_id: UUID
    employee_id: UUID
    title: str
    body: str
    read: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class ImportRequest(_M):
    """Bring an existing AI conversation into Studio. Reads only: no model call."""
    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    employee_id: UUID
    provider: ProviderKind
    op: Literal["list", "read"]
    source_ref: Optional[str] = None
    work_folder: Optional[str] = None
    command_id: Optional[str] = None
    status: Literal["queued", "done", "failed"] = "queued"
    rows: list[dict[str, Any]] = Field(default_factory=list)
    raw_text: Optional[str] = None
    error: Optional[str] = None
    conversation_id: Optional[UUID] = None
    created_at: datetime = Field(default_factory=utcnow)


class Worktree(_M):
    """A git worktree the Runner made so an AI can edit without touching the main checkout."""
    id: UUID = Field(default_factory=uuid4)
    conversation_id: UUID
    project_id: UUID
    repo: str
    path: Optional[str] = None
    branch: str
    base_sha: Optional[str] = None
    status: Literal["requested", "ready", "removed", "failed"] = "requested"
    command_id: Optional[str] = None
    previous_work_folder: str
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
