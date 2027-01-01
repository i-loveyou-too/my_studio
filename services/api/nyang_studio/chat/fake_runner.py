"""DEMO-only runner: plays fixture streams for queued commands. Never used for the live
workspace and never talks to a real provider. It verifies each ticket like the Mac Runner."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from .gate import FREE_COMMANDS, ModelCallGate, Ticket, digest, sign
from .service import ChatService

FIX = Path(__file__).resolve().parents[4] / "fixtures" / "chat"


def _load(name: str) -> list[dict]:
    d = json.loads((FIX / name).read_text(encoding="utf-8"))
    assert d["_fixture"]["DEMO_FIXTURE"] is True
    return d["raw"]


STREAMS = {("codex", "start_turn"): "codex_turn_v0174_schema.json",
           ("claude_code", "start_turn"): "claude_turn_stream_json.json",
           ("antigravity", "start_turn"): "agy_acp_turn.json",
           ("codex", "approval_response"): "codex_after_approval.json",
           ("codex", "interrupt"): "codex_interrupted.json",
           ("claude_code", "interrupt"): "claude_interrupted.json",
           ("antigravity", "interrupt"): "agy_interrupted.json"}


def verify(gate: ModelCallGate, cmd) -> None:
    if cmd.command_type in FREE_COMMANDS:
        return
    t = cmd.ticket or {}
    body = {k: t.get(k) for k in ("id", "user_action_id", "conversation_id", "command_type", "payload_sha256", "expires_at")}
    if t.get("signature") != sign(gate.secret, body) or t.get("payload_sha256") != digest(cmd.payload):
        raise PermissionError("bad ticket")


def run_pending(svc: ChatService) -> int:
    n = 0
    for cmd in svc.take_commands():
        verify(svc.gate, cmd)
        name = STREAMS.get((cmd.provider, cmd.command_type))
        if name:
            svc.ingest_chat_events(UUID(cmd.conversation_id), UUID(cmd.run_id), _load(name))
        n += 1
    return n
