"""Scoped keys for the agent link. A key reaches only the tasks the user handed to one
friend (employee). Shown once, stored as sha256, expires, revocable."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from ..chat.storage import ChatDB

PREFIX = "nyl_"
DEFAULT_DAYS = 30
MAX_DAYS = 90


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create(db: ChatDB, agent: str, employee_id: str, label: str = "", days: int = DEFAULT_DAYS) -> dict:
    if not 1 <= days <= MAX_DAYS:
        raise ValueError(f"days must be 1..{MAX_DAYS}")
    token = PREFIX + secrets.token_urlsafe(32)
    ref = _sha(token)[:10]
    now = _now()
    with db._lock:
        db.q("INSERT INTO agent_tokens(token_sha256, ref, agent, employee_id, label, created_at, expires_at) "
                        "VALUES (?,?,?,?,?,?,?)", (_sha(token), ref, agent, employee_id, label[:60], now.isoformat(),
                                                   (now + timedelta(days=days)).isoformat()))
    return {"token": token, "ref": ref, "agent": agent, "employee_id": employee_id,
            "expires_at": (now + timedelta(days=days)).isoformat()}


def lookup(db: ChatDB, token: Optional[str]) -> Optional[dict]:
    if not token or not token.startswith(PREFIX) or len(token) > 100:
        return None
    r = db.q("SELECT ref, agent, employee_id, expires_at, revoked_at FROM agent_tokens WHERE token_sha256=?",
                        (_sha(token),)).fetchone()
    if not r or r[4] is not None or datetime.fromisoformat(r[3]) < _now():
        return None
    with db._lock:
        db.q("UPDATE agent_tokens SET last_used_at=? WHERE ref=?", (_now().isoformat(), r[0]))
    return {"ref": r[0], "agent": r[1], "employee_id": r[2]}


def listing(db: ChatDB) -> list[dict]:
    cols = ("ref", "agent", "employee_id", "label", "created_at", "expires_at", "revoked_at", "last_used_at")
    return [dict(zip(cols, r)) for r in db.q(f"SELECT {', '.join(cols)} FROM agent_tokens ORDER BY created_at DESC")]


def revoke(db: ChatDB, ref: str) -> bool:
    with db._lock:
        return db.q("UPDATE agent_tokens SET revoked_at=? WHERE ref=? AND revoked_at IS NULL",
                               (_now().isoformat(), ref)).rowcount == 1


def revoke_all(db: ChatDB) -> int:
    with db._lock:
        return db.q("UPDATE agent_tokens SET revoked_at=? WHERE revoked_at IS NULL", (_now().isoformat(),)).rowcount
