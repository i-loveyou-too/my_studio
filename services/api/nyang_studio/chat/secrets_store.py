"""Secrets at rest (Crosswalk key, Runner token): AES-256-GCM with a master key that lives
outside the database (server: NYANG_MASTER_KEY or NYANG_MASTER_KEY_FILE from the deploy's
.env / secret file; Mac-only: ~/.nyang-studio/master-key, 0600, made on first use).

A database dump alone never reveals a secret. Values are never logged or returned by the API;
the API only says whether a secret is set.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Optional

from .storage import ChatDB

PREFIX = "secret:"
NAMES = {"crosswalk_key", "runner_token"}


class MasterKeyMissing(RuntimeError):
    pass


def load_master_key(create_at: Optional[Path] = None) -> bytes:
    raw = os.environ.get("NYANG_MASTER_KEY")
    f = os.environ.get("NYANG_MASTER_KEY_FILE")
    if not raw and f and Path(f).is_file():
        raw = Path(f).read_text().strip()
    if not raw and create_at is not None:
        create_at = Path(create_at)
        if not create_at.exists():
            create_at.parent.mkdir(parents=True, exist_ok=True)
            create_at.write_text(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
            os.chmod(create_at, 0o600)
        if create_at.stat().st_mode & 0o077:
            raise MasterKeyMissing(f"{create_at}: 다른 사용자가 읽을 수 있어요 (chmod 600)")
        raw = create_at.read_text().strip()
    if not raw:
        raise MasterKeyMissing("NYANG_MASTER_KEY가 없어요 (서버 .env 또는 비밀 파일)")
    key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    if len(key) != 32:
        raise MasterKeyMissing("NYANG_MASTER_KEY는 32바이트(base64)여야 해요")
    return key


class Secrets:
    def __init__(self, db: ChatDB, master_key: bytes):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.db, self._aead = db, AESGCM(master_key)
        self._fp = hashlib.sha256(b"nyang-master-check" + master_key).hexdigest()[:16]
        stored = db.kv_get("secret_key_check")
        if stored is None:
            db.kv_set("secret_key_check", self._fp)
        elif not hmac.compare_digest(stored, self._fp):
            raise MasterKeyMissing("마스터 키가 이 DB를 만들 때의 키와 달라요 (비밀값을 풀 수 없어요)")

    def set(self, name: str, value: str) -> None:
        if name not in NAMES:
            raise KeyError(name)
        nonce = secrets.token_bytes(12)
        ct = self._aead.encrypt(nonce, value.encode(), name.encode())
        self.db.kv_set(PREFIX + name, base64.b64encode(nonce + ct).decode())

    def get(self, name: str) -> Optional[str]:
        v = self.db.kv_get(PREFIX + name)
        if not v:
            return None
        blob = base64.b64decode(v)
        return self._aead.decrypt(blob[:12], blob[12:], name.encode()).decode()

    def delete(self, name: str) -> None:
        self.db.kv_set(PREFIX + name, None)

    def is_set(self, name: str) -> bool:
        return bool(self.db.kv_get(PREFIX + name))
