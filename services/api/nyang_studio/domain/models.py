"""Domain model for 냥's 작업실 (spec §7, §8).

All timestamps are timezone-aware UTC. Display conversion to KST is a UI concern.
Unknown values stay ``None`` with ``quality=unavailable``: never 0 or 100.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=False)


# ---------------------------------------------------------------- enums
class ProviderKind(str, Enum):
    CODEX = "codex"
    CLAUDE_CODE = "claude_code"
    ANTIGRAVITY = "antigravity"
    MUSE = "muse"
    PICKLE = "pickle"
    CHATGPT_DOTS = "chatgpt_dots"


class Capability(str, Enum):
    OBSERVE = "OBSERVE"
    DISPATCH = "DISPATCH"
    APPROVE = "APPROVE"
    CANCEL = "CANCEL"
    RESUME = "RESUME"
    QUOTA = "QUOTA"
    CONTEXT = "CONTEXT"
    IMPORT = "IMPORT"
    DEEP_LINK = "DEEP_LINK"


class SupportLevel(str, Enum):
    SUPPORTED = "supported"
    PARTIAL = "partial"
    MANUAL = "manual"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class Verification(str, Enum):
    DOC_ONLY = "doc_only"            # official docs say so; not run anywhere
    FIXTURE_TESTED = "fixture_tested"  # parser tested against sanitized fixtures
    DEVICE_VERIFIED = "device_verified"  # observed on the user's Mac with evidence


class Quality(str, Enum):
    VERIFIED = "verified"
    DERIVED = "derived"
    MANUAL = "manual"
    STALE = "stale"
    UNAVAILABLE = "unavailable"


class AuthMode(str, Enum):
    SUBSCRIPTION_LOGIN = "subscription_login"
    API_KEY = "api_key"
    OAUTH_TOKEN = "oauth_token"
    THIRD_PARTY = "third_party"
    NONE = "none"
    UNKNOWN = "unknown"


class BillingMode(str, Enum):
    SUBSCRIPTION = "subscription"
    API_METERED = "api_metered"
    FREE = "free"
    UNKNOWN = "unknown"


class SessionState(str, Enum):
    UNKNOWN = "UNKNOWN"
    IDLE = "IDLE"
    ACTIVE = "ACTIVE"  # generic busy when the provider gives no finer evidence
    THINKING = "THINKING"
    WORKING = "WORKING"
    READING = "READING"
    TESTING = "TESTING"
    REVIEWING = "REVIEWING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    WAITING_INPUT = "WAITING_INPUT"
    LIMIT_PAUSED = "LIMIT_PAUSED"
    FAILED = "FAILED"
    COMPLETED = "COMPLETED"
    MANUAL = "MANUAL"  # external friend tracked by hand; never animated as working


class ConnectionOverlay(str, Enum):
    ONLINE = "ONLINE"
    STALE = "STALE"
    OFFLINE = "OFFLINE"
    NOT_APPLICABLE = "NOT_APPLICABLE"  # manual friends have no live connection


class TaskState(str, Enum):
    DRAFT = "DRAFT"
    PLANNING = "PLANNING"
    QUEUED = "QUEUED"
    ASSIGNED = "ASSIGNED"
    RUNNING = "RUNNING"
    REVIEW = "REVIEW"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELED = "CANCELED"
    BLOCKED = "BLOCKED"
    PAUSED_LIMIT = "PAUSED_LIMIT"
    NEEDS_MANUAL = "NEEDS_MANUAL"


class EventType(str, Enum):
    SESSION_DISCOVERED = "session.discovered"
    SESSION_STARTED = "session.started"
    SESSION_ENDED = "session.ended"
    SESSION_STATUS = "session.status"  # provider-reported thread status (Codex thread/status/changed)
    TURN_STARTED = "turn.started"
    TURN_COMPLETED = "turn.completed"
    TURN_INTERRUPTED = "turn.interrupted"
    TOOL_STARTED = "tool.started"
    TOOL_COMPLETED = "tool.completed"
    SUBAGENT_LINKED = "subagent.linked"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_RESOLVED = "approval.resolved"
    INPUT_REQUESTED = "input.requested"
    CONTEXT_UPDATED = "context.updated"
    QUOTA_UPDATED = "quota.updated"
    CONNECTION_LOST = "connection.lost"
    CONNECTION_RESTORED = "connection.restored"
    RUN_CHECKPOINTED = "run.checkpointed"
    RUN_FAILED = "run.failed"
    RUN_COMPLETED = "run.completed"
    ARTIFACT_ADDED = "artifact.added"
    HANDOFF_ACCEPTED = "handoff.accepted"
    REVIEW_VERDICT = "review.verdict"
    MANUAL_STATUS_SET = "manual.status_set"


class ToolCategory(str, Enum):
    EDIT = "edit"
    READ = "read"
    SHELL = "shell"
    TEST = "test"
    SEARCH = "search"
    WEB = "web"
    REVIEW = "review"
    OTHER = "other"


class Sensitivity(str, Enum):
    METADATA = "metadata"
    SUMMARY = "summary"
    CONTENT = "content"  # off by default; never stored unless the user enables it


class DataOrigin(str, Enum):
    LIVE = "live"
    FIXTURE = "fixture"  # DEMO workspace only (spec §0.7)


# ---------------------------------------------------------------- entities
class CapabilityEntry(_Model):
    capability: Capability
    level: SupportLevel
    verification: Verification = Verification.DOC_ONLY
    via: str = Field(..., description="Official interface, e.g. 'app-server account/rateLimits/read'")
    notes: str = ""
    doc_url: Optional[str] = None
    doc_observed_at: Optional[str] = None
    confidence: Literal["H", "M", "L"] = "M"


class ProviderDescriptor(_Model):
    kind: ProviderKind
    display_name: str
    friend_names: list[str]
    adapter_version: str
    integration: Literal["local_cli", "manual"]
    capabilities: list[CapabilityEntry]
    detected_version: Optional[str] = None
    real_connection: Literal["not_probed", "connected", "auth_required", "unavailable", "manual"] = "not_probed"


class Employee(_Model):
    id: UUID = Field(default_factory=uuid4)
    workspace_id: UUID
    display_name: str
    role: str
    persona: str = ""
    skin_id: str
    primary_provider: Optional[ProviderKind] = None
    is_mascot: bool = False
    archived: bool = False


class ProviderAccount(_Model):
    id: UUID = Field(default_factory=uuid4)
    workspace_id: UUID
    provider: ProviderKind
    account_ref: str = Field(..., description="Pseudonymous label, never an email or token")
    auth_mode: AuthMode = AuthMode.UNKNOWN
    billing_mode: BillingMode = BillingMode.UNKNOWN
    status: Literal["unknown", "ok", "auth_required", "error"] = "unknown"
    plan_label: Optional[str] = Field(None, description="Plan name as the provider reports it, e.g. Codex planType")
    runner_id: Optional[UUID] = None


class ContextSample(_Model):
    used_tokens: Optional[int] = None
    window_tokens: Optional[int] = None
    used_pct: Optional[float] = None
    basis: Literal["model_window", "auto_compact_window", "unknown"] = "unknown"
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cached_tokens: Optional[int] = None
    is_estimate: bool = False
    observed_at: datetime
    source: str
    quality: Quality

    @field_validator("used_pct")
    @classmethod
    def _pct_range(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and not (0 <= v <= 100):
            raise ValueError("used_pct out of range")
        return v


class Session(_Model):
    id: UUID = Field(default_factory=uuid4)
    provider: ProviderKind
    provider_account_id: UUID
    provider_session_ref: str
    employee_id: Optional[UUID] = None
    project_id: Optional[UUID] = None
    model_id: Optional[str] = None
    cwd_label: Optional[str] = None
    state: SessionState = SessionState.UNKNOWN
    overlay: ConnectionOverlay = ConnectionOverlay.ONLINE
    active_tools: int = 0
    state_confidence: Literal["provider", "inferred"] = "inferred"
    studio_owned: bool = False
    observed_at: datetime = Field(default_factory=utcnow)
    last_seq: Optional[int] = None
    last_activity_at: Optional[datetime] = Field(None, description="Provider's own updatedAt, if given")
    context: Optional[ContextSample] = None
    external_link: Optional[str] = None
    manual_status: Optional[str] = None
    last_user_sync_at: Optional[datetime] = None
    origin: DataOrigin = DataOrigin.LIVE


class QuotaWindow(_Model):
    provider: ProviderKind
    provider_account_id: UUID
    model_group: str = Field(..., description="Exactly as returned by the provider")
    bucket_id: str
    label: Optional[str] = None
    window_minutes: Optional[int] = None
    unit: Literal["percent", "count", "usd", "unknown"] = "percent"
    used_pct: Optional[float] = None
    remaining_pct: Optional[float] = None
    remaining_count: Optional[float] = None
    limit_count: Optional[float] = None
    resets_at: Optional[datetime] = None
    observed_at: datetime
    source: str
    quality: Quality
    error_code: Optional[str] = None
    limit_reached: Optional[bool] = Field(None, description="Provider says this limit is hit (None = not reported)")
    origin: DataOrigin = DataOrigin.LIVE

    @model_validator(mode="after")
    def _check(self) -> "QuotaWindow":
        for name in ("used_pct", "remaining_pct"):
            v = getattr(self, name)
            if v is not None and not (0 <= v <= 100):
                raise ValueError(f"{name} out of range")
        if self.quality == Quality.UNAVAILABLE and (self.used_pct is not None or self.remaining_pct is not None):
            raise ValueError("unavailable quota must not carry numbers")
        return self


class StudioEvent(_Model):
    """Common event envelope (spec §8)."""

    event_id: UUID = Field(default_factory=uuid4)
    source: str
    source_version: Optional[str] = None
    workspace_id: Optional[UUID] = None
    runner_id: Optional[UUID] = None
    provider: ProviderKind
    provider_account_id: Optional[UUID] = None
    provider_session_ref: Optional[str] = None
    task_id: Optional[UUID] = None
    provider_sequence: Optional[int] = None
    observed_at: datetime
    ingested_at: Optional[datetime] = None
    type: EventType
    quality: Quality = Quality.VERIFIED
    payload: dict[str, Any] = Field(default_factory=dict)
    sensitivity: Sensitivity = Sensitivity.METADATA
    origin: DataOrigin = DataOrigin.LIVE


class Approval(_Model):
    id: UUID = Field(default_factory=uuid4)
    provider: ProviderKind
    provider_session_ref: str
    provider_request_id: Optional[str] = None
    action: str
    scope_digest: str
    risk: Literal["low", "medium", "high"] = "medium"
    requested_at: datetime
    deadline: Optional[datetime] = None
    decision: Optional[Literal["approve", "deny"]] = None
    decided_at: Optional[datetime] = None
    consumed_at: Optional[datetime] = None
    version: int = 1


class ManualBrief(_Model):
    """Copyable brief for providers without an external control API (spec §5.4)."""

    provider: ProviderKind
    employee_name: str
    goal: str
    deliverable_format: str
    project: Optional[str] = None
    context: str = ""
    constraints: list[str] = Field(default_factory=list)
    approval_required_for: list[str] = Field(default_factory=list)


class ImportedArtifact(_Model):
    id: UUID = Field(default_factory=uuid4)
    provider: ProviderKind
    employee_id: Optional[UUID] = None
    kind: Literal["link", "file", "note"]
    title: str
    content_uri: Optional[str] = None
    sha256: Optional[str] = None
    imported_at: datetime = Field(default_factory=utcnow)
    provenance: Literal["user_import"] = "user_import"


class ErrorEnvelope(_Model):
    code: str
    message: str
    trace_id: str
    retryable: bool = False
