"""Read-only bridge to ``codex app-server`` (stdio JSON-RPC).

Observe mode: initialize, thread/list and account/rateLimits/read on timers, and forward
every notification. Only calls that cost no quota are allowed (user rule 2026-12-29):
an allowlist, not a denylist, so a new or renamed method can never slip through.
It never sends thread/start, turn/start, thread/resume or approval answers.
Server-initiated approval requests are forwarded (so the friend shows a letter) but
left for the user to answer in Codex itself.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from typing import Callable, Optional

# Every method this bridge may send. All are reads that start no model turn.
ALLOWED_METHODS = {"initialize", "initialized", "thread/list", "thread/loaded/list", "thread/read",
                   "account/rateLimits/read"}


class CodexBridge:
    def __init__(self, emit: Callable[[object], None], argv: Optional[list[str]] = None,
                 quota_interval_s: float = 300.0, thread_interval_s: float = 60.0, client_version: str = "0.0.1"):
        self.argv = argv or ["codex", "app-server"]
        self.emit = emit
        self.quota_interval_s = quota_interval_s
        self.thread_interval_s = thread_interval_s
        self.client_version = client_version
        self._id = 0
        self._stop = threading.Event()
        self.p: Optional[subprocess.Popen] = None

    def _send(self, method: str, params: Optional[dict] = None, notify: bool = False) -> Optional[int]:
        if method not in ALLOWED_METHODS:
            raise PermissionError(f"observe mode never calls {method} (spends quota only on user tasks)")
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        mid = None
        if not notify:
            self._id += 1
            mid = msg["id"] = self._id
        assert self.p and self.p.stdin
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        return mid

    def start(self) -> None:
        self.p = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()
        self._send("initialize", {"clientInfo": {"name": "nyang_studio", "title": "냥's 작업실",
                                                 "version": self.client_version}})
        self._send("initialized", notify=True)
        threading.Thread(target=self._loop, args=("thread/list", {"limit": 20}, self.thread_interval_s),
                         daemon=True).start()
        threading.Thread(target=self._loop, args=("account/rateLimits/read", None, self.quota_interval_s),
                         daemon=True).start()

    def _loop(self, method: str, params: Optional[dict], interval: float) -> None:
        """Re-reading thread/list lets the user's own work show up passively: a changed
        updatedAt or status means that thread was used, with no turn started by Studio."""
        while not self._stop.is_set():
            try:
                self._send(method, params)
            except (BrokenPipeError, ValueError, OSError):
                return
            self._stop.wait(interval)

    def _read(self) -> None:
        assert self.p and self.p.stdout
        for line in self.p.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == 1 and "result" in msg:
                continue  # initialize response: nothing to forward
            self.emit(msg)

    def stop(self) -> None:
        self._stop.set()
        if self.p:
            try:
                self.p.stdin.close()
            except Exception:
                pass
            self.p.terminate()
            try:
                self.p.wait(5)
            except subprocess.TimeoutExpired:
                self.p.kill()
