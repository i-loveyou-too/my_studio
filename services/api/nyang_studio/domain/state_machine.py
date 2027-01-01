"""Event → session state reducer (spec §8).

Rules
- Approval / input waits and failures are "sticky": a tool event does not overwrite them.
  Only the event that resolves them (approval.resolved, turn.*, session.ended) clears them.
- Without provider evidence for thinking, busy sessions are ``ACTIVE`` (generic).
- Concurrent tools: keep an active count; state follows the highest-priority running tool.
- Connection overlay (ONLINE/STALE/OFFLINE) is separate from the business state.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .models import (
    ConnectionOverlay,
    EventType,
    SessionState,
    StudioEvent,
    ToolCategory,
)

TOOL_STATE = {
    ToolCategory.EDIT: SessionState.WORKING,
    ToolCategory.SHELL: SessionState.WORKING,
    ToolCategory.TEST: SessionState.TESTING,
    ToolCategory.READ: SessionState.READING,
    ToolCategory.SEARCH: SessionState.READING,
    ToolCategory.WEB: SessionState.READING,
    ToolCategory.REVIEW: SessionState.REVIEWING,
    ToolCategory.OTHER: SessionState.ACTIVE,
}

STICKY = {
    SessionState.WAITING_APPROVAL,
    SessionState.WAITING_INPUT,
    SessionState.FAILED,
    SessionState.LIMIT_PAUSED,
}

# Higher wins when several tools run at once.
PRIORITY = {
    SessionState.TESTING: 5,
    SessionState.WORKING: 4,
    SessionState.REVIEWING: 3,
    SessionState.READING: 2,
    SessionState.ACTIVE: 1,
}

DEFAULT_HEARTBEAT_TIMEOUT = timedelta(seconds=60)
DEFAULT_STALE_AFTER = timedelta(minutes=15)


class SessionStateMachine:
    def __init__(self) -> None:
        self.state = SessionState.UNKNOWN
        self.running_tools: dict[str, SessionState] = {}
        self.confidence = "inferred"

    @property
    def active_tools(self) -> int:
        return len(self.running_tools)

    def _busy_state(self) -> SessionState:
        if not self.running_tools:
            return SessionState.ACTIVE
        return max(self.running_tools.values(), key=lambda s: PRIORITY.get(s, 0))

    def apply(self, ev: StudioEvent) -> SessionState:
        t = ev.type
        p = ev.payload
        if t in (EventType.SESSION_DISCOVERED, EventType.SESSION_STARTED):
            if self.state == SessionState.UNKNOWN:
                self.state = SessionState(p.get("initial_state", SessionState.IDLE.value))
        elif t == EventType.TURN_STARTED:
            self.running_tools.clear()
            self.state = SessionState.THINKING if p.get("thinking_evidence") else SessionState.ACTIVE
        elif t == EventType.TOOL_STARTED:
            cat = ToolCategory(p.get("tool_category", "other"))
            key = str(p.get("tool_use_id") or p.get("item_id") or len(self.running_tools))
            self.running_tools[key] = TOOL_STATE[cat]
            if self.state not in STICKY:
                self.state = self._busy_state()
        elif t == EventType.TOOL_COMPLETED:
            key = str(p.get("tool_use_id") or p.get("item_id") or "")
            self.running_tools.pop(key, None)
            if self.state not in STICKY:
                self.state = self._busy_state()
        elif t == EventType.APPROVAL_REQUESTED:
            self.state = SessionState.WAITING_APPROVAL
        elif t == EventType.INPUT_REQUESTED:
            if self.state != SessionState.WAITING_APPROVAL:
                self.state = SessionState.WAITING_INPUT
        elif t == EventType.APPROVAL_RESOLVED:
            if self.state in (SessionState.WAITING_APPROVAL, SessionState.WAITING_INPUT):
                self.state = SessionState.ACTIVE if p.get("decision") == "deny" else self._busy_state()
        elif t == EventType.SESSION_STATUS:
            st = p.get("thread_status")
            flags = set(p.get("active_flags") or [])
            if st == "active":
                if "waitingOnApproval" in flags:
                    self.state = SessionState.WAITING_APPROVAL
                elif "waitingOnUserInput" in flags:
                    self.state = SessionState.WAITING_INPUT
                elif self.state in (SessionState.UNKNOWN, SessionState.IDLE, SessionState.COMPLETED,
                                    SessionState.WAITING_APPROVAL, SessionState.WAITING_INPUT):
                    self.state = self._busy_state()
            elif st in ("idle", "notLoaded"):
                self.running_tools.clear()
                self.state = SessionState.IDLE
            elif st == "systemError":
                self.state = SessionState.FAILED
        elif t == EventType.TURN_COMPLETED:
            self.running_tools.clear()
            status = p.get("status", "completed")
            self.state = SessionState.FAILED if status == "failed" else SessionState.IDLE
        elif t == EventType.TURN_INTERRUPTED:
            self.running_tools.clear()
            self.state = SessionState.IDLE
        elif t == EventType.QUOTA_UPDATED and p.get("exhausted"):
            self.state = SessionState.LIMIT_PAUSED
        elif t == EventType.RUN_FAILED:
            self.state = SessionState.FAILED
        elif t == EventType.SESSION_ENDED:
            self.running_tools.clear()
            self.state = SessionState.COMPLETED
        elif t == EventType.MANUAL_STATUS_SET:
            self.state = SessionState.MANUAL
        if ev.quality.value == "verified" and t != EventType.MANUAL_STATUS_SET:
            self.confidence = "provider"
        return self.state


def overlay_for(last_seen: datetime, now: datetime,
                heartbeat_timeout: timedelta = DEFAULT_HEARTBEAT_TIMEOUT,
                stale_after: timedelta = DEFAULT_STALE_AFTER,
                connected: bool = True) -> ConnectionOverlay:
    if not connected:
        return ConnectionOverlay.OFFLINE
    age = now - last_seen
    if age > stale_after:
        return ConnectionOverlay.OFFLINE
    if age > heartbeat_timeout:
        return ConnectionOverlay.STALE
    return ConnectionOverlay.ONLINE


# ---- task lifecycle (spec §8): allowed transitions only
from .models import TaskState as T  # noqa: E402

TASK_TRANSITIONS: dict[T, set[T]] = {
    T.DRAFT: {T.PLANNING, T.CANCELED},
    T.PLANNING: {T.QUEUED, T.DRAFT, T.CANCELED, T.NEEDS_MANUAL},
    T.QUEUED: {T.ASSIGNED, T.BLOCKED, T.CANCELED},
    T.ASSIGNED: {T.RUNNING, T.QUEUED, T.CANCELED, T.NEEDS_MANUAL},
    T.RUNNING: {T.REVIEW, T.FAILED, T.CANCELED, T.PAUSED_LIMIT, T.WAITING_APPROVAL},
    T.REVIEW: {T.WAITING_APPROVAL, T.RUNNING, T.FAILED},
    T.WAITING_APPROVAL: {T.COMPLETED, T.RUNNING, T.CANCELED},
    T.PAUSED_LIMIT: {T.QUEUED, T.CANCELED},
    T.BLOCKED: {T.QUEUED, T.CANCELED},
    T.FAILED: {T.QUEUED},
    T.NEEDS_MANUAL: {T.COMPLETED, T.CANCELED},
    T.COMPLETED: set(),
    T.CANCELED: set(),
}


class InvalidTransition(ValueError):
    pass


def transition_task(current: T, target: T, *, acceptance_passed: bool = False) -> T:
    if target not in TASK_TRANSITIONS[current]:
        raise InvalidTransition(f"{current.value} -> {target.value} not allowed")
    if target == T.COMPLETED and current != T.NEEDS_MANUAL and not acceptance_passed:
        # "code is written" is never enough; acceptance/tests/approval must pass.
        raise InvalidTransition("COMPLETED requires acceptance_passed=True")
    return target
