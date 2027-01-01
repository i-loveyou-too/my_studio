"""Local spool: batches are numbered per stream and kept on disk until the server accepts them.

The server drops a batch whose (runner_stream, runner_seq) it already saw, so resending
after a crash or network loss is safe (at-least-once, spec §6).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Callable, Optional


class Spool:
    def __init__(self, path: Path, stream: str):
        self.path = Path(path)
        self.stream = stream
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq = 0
        self._pending: list[dict[str, Any]] = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self._pending.append(rec)
                    self._seq = max(self._seq, rec["runner_seq"])
        os.chmod(self.path.parent, 0o700)

    def put(self, provider: str, raw: Any, source_version: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            rec = {"provider": provider, "raw": raw, "source_version": source_version,
                   "runner_stream": self.stream, "runner_seq": self._seq, "origin": "live"}
            self._pending.append(rec)
            self._persist()
            return rec

    def _persist(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in self._pending), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    def pending(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._pending)

    def flush(self, send: Callable[[dict[str, Any]], bool]) -> int:
        """Send in order; stop at the first failure so ordering is kept."""
        sent = 0
        for rec in self.pending():
            if not send(rec):
                break
            with self._lock:
                self._pending = [r for r in self._pending if r["runner_seq"] != rec["runner_seq"]]
                self._persist()
            sent += 1
        return sent
