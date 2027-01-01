"""Who may act as the user. Threats and answers (docs/adr/0008-user-action-security.md):

1. A web page in the user's browser posts to 127.0.0.1 (CSRF):
   - unsafe methods with a foreign Origin or ``Sec-Fetch-Site: cross-site`` are refused;
   - live routes need the paired session cookie (SameSite=Strict, HttpOnly) AND the
     ``X-Nyang-CSRF`` header, which a foreign page cannot read or set without CORS (none).
2. DNS rebinding (evil.example resolving to 127.0.0.1): the Host header must be a loopback
   name, so the rebound page's requests are refused.
3. Another program or another OS user on the Mac calling the API: it has no session.
   Pairing needs a one-time code that only ``python -m nyang_studio pair`` (reading the
   0600 database) can make. A program running as the same user can read that file too;
   no local server can stop that, so the runner token, database and data folder are 0600.
4. Replay / double-click: each X-Nyang-User-Action id is bound to a fingerprint of the
   request (method, path, body). The same id with another body is refused; the same id
   with the same body returns the first result and makes no new call. Model tickets are
   single-use on the server (SQLite) and on the Mac (used-id file).
5. A UI bug clicking in a loop: at most ``max_model_actions`` model-cost actions per
   minute per session.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from typing import Any, Optional
from urllib.parse import parse_qs

from ..chat.storage import ChatDB

COOKIE = "nyang_session"
CSRF_HEADER = "x-nyang-csrf"
ACTION_ID = re.compile(r"^[A-Za-z0-9_.:\-]{8,80}$")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
EXEMPT_PREFIXES = ("/api/v1/health", "/api/v1/auth/", "/api/v1/openapi.json", "/api/v1/docs", "/api/v1/runner/")
PAIRING_TTL = timedelta(minutes=10)
PAIRING_TRIES = 5


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_pairing_code(db: ChatDB) -> str:
    """8 characters from an unambiguous alphabet, valid 10 minutes, one use, 5 tries."""
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    code = "".join(secrets.choice(alphabet) for _ in range(8))
    with db._lock:
        db.q("DELETE FROM pairing_codes WHERE expires_at < ?", (_now().isoformat(),))
        db.q("INSERT INTO pairing_codes(code_sha256, expires_at) VALUES (?,?)",
                        (_sha(code), (_now() + PAIRING_TTL).isoformat()))
    return code


LOGIN_WINDOW = 600.0
LOGIN_MAX_PER_IP = 5
LOGIN_MAX_TOTAL = 20


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    return "scrypt$32768$8$1$" + salt.hex() + "$" + h.hex()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=64 * 1024 * 1024, dklen=len(bytes.fromhex(h)))
        return hmac.compare_digest(got.hex(), h)
    except (ValueError, TypeError):
        return False


def set_password(db: ChatDB, password: str) -> None:
    if len(password) < 10:
        raise ValueError("비밀번호는 10자 이상이에요")
    db.kv_set("auth:password", hash_password(password))


@dataclass
class UiSession:
    ref: str
    csrf: str


@dataclass
class Security:
    db: Optional[ChatDB]
    require_session: bool = True
    allowed_hosts: set[str] = field(default_factory=lambda: set(LOOPBACK_HOSTS))
    allowed_origins: set[str] = field(default_factory=set)  # empty = any loopback origin
    max_model_actions: int = 20
    secure_cookies: bool = False
    _recent: dict[str, list[float]] = field(default_factory=dict)
    _fails: dict[str, list[float]] = field(default_factory=dict)
    _memory_fp: dict[str, str] = field(default_factory=dict)  # demo / no-db fingerprints
    _lock: threading.Lock = field(default_factory=threading.Lock)

    # ------------------------------------------------------------ pairing & sessions
    def pair(self, code: str, label: str = "") -> tuple[str, UiSession]:
        if self.db is None:
            raise PermissionError("pairing needs the live database")
        code = (code or "").strip().upper().replace("-", "").replace(" ", "")
        with self.db._lock:
            self.db.q("DELETE FROM pairing_codes WHERE expires_at < ?", (_now().isoformat(),))
            row = self.db.q("SELECT code_sha256 FROM pairing_codes WHERE code_sha256=?", (_sha(code),)).fetchone()
            if not row:
                # count a wrong try against every live code, so guessing burns them
                self.db.q("UPDATE pairing_codes SET tries = tries + 1")
                self.db.q("DELETE FROM pairing_codes WHERE tries >= ?", (PAIRING_TRIES,))
                raise PermissionError("pairing code wrong or expired")
            self.db.q("DELETE FROM pairing_codes WHERE code_sha256=?", (row[0],))
        return self._new_session(label or "pairing")

    def _new_session(self, label: str) -> tuple[str, UiSession]:
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        ref = _sha(token)[:12]
        now = _now().isoformat()
        with self.db._lock:
            self.db.q("INSERT INTO ui_sessions(token_sha256, ref, csrf, label, created_at, last_seen_at) "
                      "VALUES (?,?,?,?,?,?)", (_sha(token), ref, csrf, label[:60], now, now))
        return token, UiSession(ref=ref, csrf=csrf)

    def password_set(self) -> bool:
        return bool(self.db and self.db.kv_get("auth:password"))

    def login(self, password: str, ip: str, label: str = "") -> tuple[str, UiSession]:
        """Password sign-in for phones and other browsers. 5 wrong tries per address and 20 in
        total per 10 minutes, then it waits."""
        if self.db is None or not self.password_set():
            raise PermissionError("password_not_set")
        now = time.monotonic()
        with self._lock:
            for k in (ip, "*"):
                self._fails[k] = [t for t in self._fails.get(k, []) if now - t < LOGIN_WINDOW]
            if len(self._fails[ip]) >= LOGIN_MAX_PER_IP or len(self._fails["*"]) >= LOGIN_MAX_TOTAL:
                raise OverflowError("too_many_tries")
        if not verify_password(password or "", self.db.kv_get("auth:password")):
            with self._lock:
                self._fails[ip].append(now)
                self._fails["*"].append(now)
            raise PermissionError("wrong_password")
        return self._new_session(label or "login")

    def session(self, token: Optional[str]) -> Optional[UiSession]:
        if not token or self.db is None:
            return None
        row = self.db.q("SELECT ref, csrf FROM ui_sessions WHERE token_sha256=?", (_sha(token),)).fetchone()
        return UiSession(ref=row[0], csrf=row[1]) if row else None

    def logout(self, token: str) -> None:
        if self.db is not None:
            with self.db._lock:
                self.db.q("DELETE FROM ui_sessions WHERE token_sha256=?", (_sha(token),))

    def revoke_all(self) -> int:
        if self.db is None:
            return 0
        with self.db._lock:
            return self.db.q("DELETE FROM ui_sessions").rowcount

    # ------------------------------------------------------------ actions
    def check_action(self, client_action_id: str, fingerprint: str, workspace: str, kind: str,
                     session_ref: Optional[str], costs_model: bool) -> None:
        if not ACTION_ID.match(client_action_id or ""):
            raise ValueError("bad_action_id")
        key = f"{workspace}:{client_action_id}"
        if workspace == "live" and self.db is not None:
            row = self.db.action_get(client_action_id)
            if row and row["fingerprint"] and row["fingerprint"] != fingerprint:
                raise LookupError("action_id_reused")
            if not row:
                self.db.action_put(client_action_id, kind, fingerprint, session_ref)
        else:
            with self._lock:
                old = self._memory_fp.setdefault(key, fingerprint)
            if old != fingerprint:
                raise LookupError("action_id_reused")
        if costs_model:
            self._rate(session_ref or workspace)

    def _rate(self, who: str) -> None:
        now = time.monotonic()
        with self._lock:
            q = [t for t in self._recent.get(who, []) if now - t < 60]
            if len(q) >= self.max_model_actions:
                self._recent[who] = q
                raise OverflowError("too_many_actions")
            q.append(now)
            self._recent[who] = q


def fingerprint(method: str, path: str, body: bytes) -> str:
    return hashlib.sha256(method.encode() + b" " + path.encode() + b"\n" + body).hexdigest()


class GuardMiddleware:
    """Pure ASGI, so streaming responses pass through untouched."""

    def __init__(self, app: Any, sec: Security):
        self.app, self.sec = app, sec

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        h = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        host = h.get("host", "")
        hostname = host[1:].split("]")[0] if host.startswith("[") else host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        if hostname not in self.sec.allowed_hosts:
            return await _deny(send, 421, "bad_host", "이 주소로는 열 수 없어요 (127.0.0.1 또는 localhost로 열어 주세요)")
        method, path = scope["method"], scope["path"]
        origin = h.get("origin")
        if method not in SAFE_METHODS:
            if origin and not self._origin_ok(origin):
                return await _deny(send, 403, "cross_origin", "다른 사이트에서 보낸 요청은 받지 않아요")
            if h.get("sec-fetch-site") == "cross-site":
                return await _deny(send, 403, "cross_site", "다른 사이트에서 보낸 요청은 받지 않아요")
        ws = (parse_qs(scope.get("query_string", b"").decode()).get("workspace") or ["live"])[0]
        scope.setdefault("state", {})
        if (self.sec.require_session and ws == "live" and path.startswith("/api/v1/")
                and not path.startswith(EXEMPT_PREFIXES)):
            c = SimpleCookie()
            try:
                c.load(h.get("cookie", ""))
            except Exception:
                pass
            tok = c[COOKIE].value if COOKIE in c else None
            s = self.sec.session(tok)
            if s is None:
                return await _deny(send, 401, "login_required",
                                   "먼저 로그인해 주세요 (비밀번호, 또는 서버에서 만든 연결 코드)")
            if method not in SAFE_METHODS and not hmac.compare_digest(h.get(CSRF_HEADER, "").encode(), s.csrf.encode()):
                return await _deny(send, 403, "csrf", "화면을 새로 고친 뒤 다시 눌러 주세요")
            scope["state"]["ui_session_ref"] = s.ref
        return await self.app(scope, receive, send)

    def _origin_ok(self, origin: str) -> bool:
        if self.sec.allowed_origins:
            return origin in self.sec.allowed_origins
        m = re.match(r"^https?://(\[::1\]|[^:/]+)(:\d+)?$", origin)
        return bool(m and m.group(1) in self.sec.allowed_hosts)


async def _deny(send, status: int, code: str, message: str) -> None:
    body = json.dumps({"error": {"code": code, "message": message, "retryable": False}}, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})
