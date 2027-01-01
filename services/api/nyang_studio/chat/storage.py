"""Durable chat history: SQLite on one machine, or PostgreSQL on a server. Same tables.

- ChatDB: SQLite file (Mac-only setup). PgChatDB: PostgreSQL (server setup, NYANG_DATABASE_URL).
- All SQL goes through ``q()`` with ``?`` placeholders; PgChatDB turns them into ``%s``.

- File: <data_dir>/live/nyang.db, mode 0600, WAL journal. Demo keeps no file.
- Migrations: ordered list below; ``PRAGMA user_version`` holds the applied version.
  Never edit an applied migration; add a new one.
- Entity rows keep the pydantic model as JSON (``body``) plus a few indexed columns, so a
  model field can be added without a migration. Things that must survive a restart for
  safety (used ticket ids, seen user-action ids, UI sessions) have their own tables.
- Backups: ``backup()`` uses SQLite's online backup API (safe while the server runs),
  keeps the newest ``keep`` files. The server makes one when it starts if the last one
  is older than a day (no timer), on the user's button, and on ``python -m nyang_studio backup``.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

ENTITY_TABLES = ("projects", "conversations", "messages", "attachments", "runs", "meetings", "handoffs",
                 "notifications", "imports", "worktrees")

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
        CREATE TABLE projects(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE conversations(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE INDEX ix_conversations_parent ON conversations(parent_id);
        CREATE TABLE messages(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE INDEX ix_messages_parent ON messages(parent_id, sort);
        CREATE TABLE attachments(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE runs(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE INDEX ix_runs_parent ON runs(parent_id);
        CREATE TABLE meetings(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE handoffs(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE kv(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE tickets_used(id TEXT PRIMARY KEY, used_at TEXT NOT NULL);
        CREATE TABLE user_actions(client_action_id TEXT PRIMARY KEY, kind TEXT, fingerprint TEXT,
                                  session_ref TEXT, result TEXT, created_at TEXT NOT NULL);
        CREATE TABLE command_queue(id TEXT PRIMARY KEY, sort INTEGER NOT NULL, body TEXT NOT NULL);
        CREATE TABLE approvals(key TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE crosswalk_targets(employee_id TEXT PRIMARY KEY, body TEXT NOT NULL);
    """),
    (2, """
        CREATE TABLE notifications(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE INDEX ix_notifications_sort ON notifications(sort);
        CREATE TABLE imports(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE worktrees(id TEXT PRIMARY KEY, parent_id TEXT, sort INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE ui_sessions(token_sha256 TEXT PRIMARY KEY, ref TEXT NOT NULL, csrf TEXT NOT NULL,
                                 label TEXT, created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL);
        CREATE TABLE pairing_codes(code_sha256 TEXT PRIMARY KEY, expires_at TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0);
    """),
    (3, """
        CREATE TABLE agent_tokens(token_sha256 TEXT PRIMARY KEY, ref TEXT NOT NULL UNIQUE, agent TEXT NOT NULL,
                                  employee_id TEXT NOT NULL, label TEXT, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                                  revoked_at TEXT, last_used_at TEXT);
        CREATE TABLE agent_tasks(id TEXT PRIMARY KEY, agent TEXT NOT NULL, employee_id TEXT NOT NULL,
                                 conversation_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
                                 status TEXT NOT NULL, status_note TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE INDEX ix_agent_tasks_agent ON agent_tasks(agent, status);
        CREATE TABLE agent_events(seq INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT NOT NULL, token_ref TEXT NOT NULL,
                                  kind TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL, applied INTEGER NOT NULL DEFAULT 0);
    """),
]
LATEST = MIGRATIONS[-1][0]


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ChatDB:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(self.path.parent, 0o700)
        new = not self.path.exists()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        if new:
            os.chmod(self.path, 0o600)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.RLock()
        self._depth = 0
        self.migrate()

    def q(self, sql: str, params: tuple = ()):
        with self._lock:
            return self.conn.execute(sql, params)

    # ------------------------------------------------------------ schema
    @property
    def version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def migrate(self) -> list[int]:
        applied = []
        with self._lock:
            for v, sql in MIGRATIONS:
                if v <= self.version:
                    continue
                self.conn.execute("BEGIN IMMEDIATE")
                try:
                    for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
                        self.conn.execute(stmt)
                    self.conn.execute(f"PRAGMA user_version={v}")
                    self.conn.execute("COMMIT")
                except Exception:
                    self.conn.execute("ROLLBACK")
                    raise
                applied.append(v)
        return applied

    @contextmanager
    def tx(self) -> Iterator[None]:
        with self._lock:
            outer = self._depth == 0
            if outer:
                self.conn.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except Exception:
                self._depth -= 1
                if outer:
                    self.conn.execute("ROLLBACK")
                raise
            self._depth -= 1
            if outer:
                self.conn.execute("COMMIT")

    # ------------------------------------------------------------ entities
    def upsert(self, table: str, id: str, body: str, parent_id: Optional[str] = None, sort: int = 0) -> None:
        assert table in ENTITY_TABLES
        with self._lock:
            self.q(f"INSERT INTO {table}(id, parent_id, sort, body) VALUES (?,?,?,?) "
                              f"ON CONFLICT(id) DO UPDATE SET parent_id=excluded.parent_id, sort=excluded.sort, body=excluded.body",
                              (id, parent_id, sort, body))

    def delete(self, table: str, id: str) -> None:
        assert table in ENTITY_TABLES
        with self._lock:
            self.q(f"DELETE FROM {table} WHERE id=?", (id,))

    def delete_children(self, table: str, parent_id: str) -> None:
        assert table in ENTITY_TABLES
        with self._lock:
            self.q(f"DELETE FROM {table} WHERE parent_id=?", (parent_id,))

    def load(self, table: str) -> list[str]:
        assert table in ENTITY_TABLES
        with self._lock:
            return [r[0] for r in self.q(f"SELECT body FROM {table} ORDER BY parent_id, sort, id")]

    # ------------------------------------------------------------ small tables
    def kv_get(self, key: str, default: Any = None) -> Any:
        r = self.q("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else default

    def kv_set(self, key: str, value: Any) -> None:
        with self._lock:
            self.q("INSERT INTO kv(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                              (key, json.dumps(value, ensure_ascii=False, default=str)))

    def ticket_used(self, tid: str) -> bool:
        return self.q("SELECT 1 FROM tickets_used WHERE id=?", (tid,)).fetchone() is not None

    def mark_ticket_used(self, tid: str) -> bool:
        """True if newly marked, False if it was already used (atomic)."""
        with self._lock:
            cur = self.q("INSERT INTO tickets_used(id, used_at) VALUES (?,?) ON CONFLICT(id) DO NOTHING", (tid, _now().isoformat()))
            return cur.rowcount == 1

    def action_get(self, client_action_id: str) -> Optional[dict]:
        r = self.q("SELECT kind, fingerprint, session_ref, result FROM user_actions WHERE client_action_id=?",
                              (client_action_id,)).fetchone()
        if not r:
            return None
        return {"kind": r[0], "fingerprint": r[1], "session_ref": r[2], "result": json.loads(r[3]) if r[3] else None}

    def action_put(self, client_action_id: str, kind: str, fingerprint: Optional[str], session_ref: Optional[str],
                   result: Any = None) -> None:
        with self._lock:
            self.q(
                "INSERT INTO user_actions(client_action_id, kind, fingerprint, session_ref, result, created_at) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(client_action_id) DO UPDATE SET result=COALESCE(excluded.result, user_actions.result)",
                (client_action_id, kind, fingerprint, session_ref,
                 json.dumps(result, ensure_ascii=False, default=str) if result is not None else None, _now().isoformat()))

    def replace_all(self, table: str, rows: list[tuple]) -> None:
        cols = {"command_queue": "(id, sort, body)", "approvals": "(key, body)", "crosswalk_targets": "(employee_id, body)"}[table]
        with self._lock:
            self.q(f"DELETE FROM {table}")
            marks = ",".join("?" * len(rows[0])) if rows else ""
            for r in rows:
                self.q(f"INSERT INTO {table}{cols} VALUES ({marks})", r)

    def rows(self, table: str) -> list[tuple]:
        order = {"command_queue": "ORDER BY sort", "approvals": "", "crosswalk_targets": ""}[table]
        return list(self.q(f"SELECT * FROM {table} {order}"))

    # ------------------------------------------------------------ backups
    def backup(self, dest_dir: Optional[Path] = None, keep: int = 14) -> Path:
        d = Path(dest_dir or self.path.parent / "backups")
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        dest = d / f"nyang-{_now().strftime('%Y%m%dT%H%M%S%fZ')}.db"
        with self._lock:
            out = sqlite3.connect(str(dest))
            try:
                self.conn.backup(out)
            finally:
                out.close()
        os.chmod(dest, 0o600)
        olds = sorted(d.glob("nyang-*.db"))
        for f in olds[:-keep] if keep > 0 else []:
            f.unlink()
        self.kv_set("last_backup_at", _now().isoformat())
        return dest

    def backup_if_stale(self, max_age: timedelta = timedelta(days=1)) -> Optional[Path]:
        if os.environ.get("NYANG_BACKUP_ON_START") == "0":
            return None
        last = self.kv_get("last_backup_at")
        if last and _now() - datetime.fromisoformat(last) < max_age:
            return None
        has_data = self.q("SELECT EXISTS(SELECT 1 FROM conversations)").fetchone()[0]
        return self.backup() if has_data else None

    def list_backups(self) -> list[dict]:
        d = self.path.parent / "backups"
        return [{"file": f.name, "size": f.stat().st_size} for f in sorted(d.glob("nyang-*.db"), reverse=True)] if d.exists() else []

    def integrity_ok(self) -> bool:
        return self.q("PRAGMA integrity_check").fetchone()[0] == "ok"

    @property
    def kind(self) -> str:
        return "sqlite"

    def close(self) -> None:
        self.conn.close()


def restore(db_path: Path, backup_file: Path) -> Path:
    """Offline restore (server stopped). Keeps the current file as <name>.before-restore."""
    db_path, backup_file = Path(db_path), Path(backup_file)
    chk = sqlite3.connect(str(backup_file))
    try:
        if chk.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("backup failed integrity check")
    finally:
        chk.close()
    if db_path.exists():
        shutil.copy2(db_path, db_path.with_suffix(".before-restore"))
    for side in ("-wal", "-shm"):
        p = Path(str(db_path) + side)
        if p.exists():
            p.unlink()
    shutil.copy2(backup_file, db_path)
    os.chmod(db_path, 0o600)
    return db_path


class PgChatDB(ChatDB):
    """PostgreSQL for the server setup. Same tables as SQLite (AUTOINCREMENT → BIGSERIAL).
    Backups use pg_dump (custom format) into ``backup_dir``."""

    def __init__(self, url: str, backup_dir: Optional[Path] = None, password: Optional[str] = None):
        import psycopg
        self.url = url
        self.path = Path(backup_dir or Path.home() / ".nyang-studio" / "backups") / "pg"  # for backup paths only
        self.conn = psycopg.connect(url, autocommit=True, **({"password": password} if password else {}))
        self._lock = threading.RLock()
        self._depth = 0
        self._tx = None
        self.migrate()

    @property
    def kind(self) -> str:
        return "postgres"

    def q(self, sql: str, params: tuple = ()):
        with self._lock:
            return self.conn.execute(sql.replace("?", "%s"), params)

    @property
    def version(self) -> int:
        self.conn.execute("CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL)")
        r = self.conn.execute("SELECT max(version) FROM schema_version").fetchone()
        return r[0] or 0

    def migrate(self) -> list[int]:
        applied = []
        with self._lock:
            for v, sql in MIGRATIONS:
                if v <= self.version:
                    continue
                with self.conn.transaction():
                    for stmt in [x.strip() for x in sql.split(";") if x.strip()]:
                        self.conn.execute(stmt.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"))
                    self.conn.execute("INSERT INTO schema_version(version) VALUES (%s)", (v,))
                applied.append(v)
        return applied

    @contextmanager
    def tx(self) -> Iterator[None]:
        with self._lock, self.conn.transaction():
            yield

    def backup(self, dest_dir: Optional[Path] = None, keep: int = 14) -> Path:
        import subprocess
        d = Path(dest_dir or self.path.parent)
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        dest = d / f"nyang-{_now().strftime('%Y%m%dT%H%M%S%fZ')}.dump"
        subprocess.run(["pg_dump", "--format=custom", "--no-owner", f"--file={dest}", f"--dbname={self.url}"],
                       check=True, capture_output=True, timeout=600)
        os.chmod(dest, 0o600)
        olds = sorted(d.glob("nyang-*.dump"))
        for f in olds[:-keep] if keep > 0 else []:
            f.unlink()
        self.kv_set("last_backup_at", _now().isoformat())
        return dest

    def list_backups(self) -> list[dict]:
        d = self.path.parent
        return [{"file": f.name, "size": f.stat().st_size} for f in sorted(d.glob("nyang-*.dump"), reverse=True)] if d.exists() else []

    def integrity_ok(self) -> bool:
        return self.q("SELECT 1").fetchone()[0] == 1


def open_db(data_dir: Optional[str] = None, database_url: Optional[str] = None) -> Optional[ChatDB]:
    """Server: NYANG_DATABASE_URL (PostgreSQL). Mac-only: <data_dir>/live/nyang.db (SQLite)."""
    url = database_url or os.environ.get("NYANG_DATABASE_URL")
    if url:
        pw_file = os.environ.get("NYANG_DATABASE_PASSWORD_FILE")
        pw = Path(pw_file).read_text().strip() if pw_file and Path(pw_file).is_file() else None
        return PgChatDB(url, Path(os.environ.get("NYANG_BACKUP_DIR") or (Path(data_dir) / "backups" if data_dir else
                                                                         Path.home() / ".nyang-studio" / "backups")), pw)
    if data_dir:
        return ChatDB(Path(data_dir) / "live" / "nyang.db")
    return None
