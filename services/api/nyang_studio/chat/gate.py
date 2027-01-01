"""ModelCallGate: the only way a model-cost command can exist.

- ``mint`` needs a UserAction with origin "user_request" (made by a route handler).
- A ticket is bound to one command (type + conversation + payload digest), expires
  after ``ttl``, and is consumed once. The Runner re-checks the HMAC signature and keeps
  its own used-id list, so a replayed or edited command is refused on the Mac too.
- ``model_calls_enabled`` is off until the user switches it on; the emergency stop
  turns it off again. Free commands (interrupt, model list) need no ticket.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Optional

from ..domain.models import utcnow
from ..policy import QuotaRuleViolation
from .models import COSTS_MODEL_TURN, UserAction

MODEL_COST_COMMANDS = {"start_turn", "steer", "approval_response"}
FREE_COMMANDS = {"interrupt"}
# Local commands cost no model quota but read or change things on the Mac (an existing
# conversation, a git worktree). They are signed the same way, so the Runner only does
# them for a real click, but they do not need "모델 호출 켜기".
LOCAL_COMMANDS = {"import_list", "import_read", "worktree_add", "worktree_diff", "worktree_remove"}
LOCAL_ACTION_KINDS = {"import", "worktree"}


def digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def sign(secret: str, body: dict[str, Any]) -> str:
    return hmac.new(secret.encode(), json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()


@dataclass
class Ticket:
    id: str
    user_action_id: str
    conversation_id: str
    command_type: str
    payload_sha256: str
    expires_at: str
    signature: str = ""

    def body(self) -> dict[str, Any]:
        return {"id": self.id, "user_action_id": self.user_action_id, "conversation_id": self.conversation_id,
                "command_type": self.command_type, "payload_sha256": self.payload_sha256,
                "expires_at": self.expires_at}


@dataclass
class ModelCallGate:
    secret: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    model_calls_enabled: bool = False
    ttl: timedelta = timedelta(minutes=2)
    _used: set[str] = field(default_factory=set)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    minted: int = 0
    # durable used-id store (ChatDB.mark_ticket_used); returns False when already used
    mark_used: Optional[Callable[[str], bool]] = None

    def _sign_new(self, action: UserAction, command_type: str, conversation_id: str, payload: dict[str, Any],
                  now: Optional[datetime]) -> Ticket:
        now = now or utcnow()
        t = Ticket(id=secrets.token_urlsafe(16), user_action_id=str(action.id), conversation_id=conversation_id,
                   command_type=command_type, payload_sha256=digest(payload),
                   expires_at=(now + self.ttl).isoformat())
        t.signature = sign(self.secret, t.body())
        return t

    def mint_local(self, action: UserAction, command_type: str, conversation_id: str, payload: dict[str, Any],
                   now: Optional[datetime] = None) -> Ticket:
        """For LOCAL_COMMANDS only. No model is called by these."""
        if action.origin != "user_request":
            raise QuotaRuleViolation("only a user request can lead to a local command")
        if command_type not in LOCAL_COMMANDS or action.kind not in LOCAL_ACTION_KINDS:
            raise QuotaRuleViolation(f"{command_type} is not a local command")
        return self._sign_new(action, command_type, conversation_id, payload, now)

    def mint(self, action: UserAction, command_type: str, conversation_id: str, payload: dict[str, Any],
             now: Optional[datetime] = None) -> Ticket:
        if action.origin != "user_request":
            raise QuotaRuleViolation("only a user request can lead to a model call")
        if command_type not in MODEL_COST_COMMANDS:
            raise ValueError(f"{command_type} needs no ticket")
        if action.kind not in COSTS_MODEL_TURN:
            raise QuotaRuleViolation(f"user action {action.kind} cannot start a model call")
        if not self.model_calls_enabled:
            raise QuotaRuleViolation("model calls are switched off (settings → 모델 호출 켜기)")
        t = self._sign_new(action, command_type, conversation_id, payload, now)
        with self._lock:
            self.minted += 1
        return t

    def consume(self, ticket: Ticket, command_type: str, conversation_id: str, payload: dict[str, Any],
                now: Optional[datetime] = None) -> None:
        """Server-side check right before a command is queued."""
        now = now or utcnow()
        if not hmac.compare_digest(ticket.signature, sign(self.secret, ticket.body())):
            raise QuotaRuleViolation("ticket signature invalid")
        if ticket.command_type != command_type or ticket.conversation_id != conversation_id:
            raise QuotaRuleViolation("ticket is for another command")
        if ticket.payload_sha256 != digest(payload):
            raise QuotaRuleViolation("command changed after the user's action")
        if now > datetime.fromisoformat(ticket.expires_at):
            raise QuotaRuleViolation("ticket expired")
        with self._lock:
            if ticket.id in self._used or (self.mark_used is not None and not self.mark_used(ticket.id)):
                raise QuotaRuleViolation("ticket already used")
            self._used.add(ticket.id)
