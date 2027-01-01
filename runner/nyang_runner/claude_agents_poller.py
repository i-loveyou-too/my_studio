"""Polls ``claude agents --json`` (session list; no model turn). Strips pid, cwd and name
before anything leaves the Mac. Any other argv is refused (user rule 2026-12-29)."""
from __future__ import annotations

import json
import subprocess
import threading
from typing import Callable, Optional

AGENTS_ARGV = ["claude", "agents", "--json"]
KEEP = ("sessionId", "kind", "startedAt", "status")


def check_argv(argv: list[str]) -> None:
    if list(argv[-2:]) != AGENTS_ARGV[1:] or any(a in ("-p", "--print", "-c", "--continue", "-r", "--resume") for a in argv):
        raise PermissionError("claude poller only runs `claude agents --json`")


def read_agents(argv: Optional[list[str]] = None, timeout: float = 20) -> object:
    argv = argv or AGENTS_ARGV
    check_argv(argv)
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        return []
    try:
        rows = json.loads(p.stdout)
    except json.JSONDecodeError:
        return []
    # the server adapter recognises a row by sessionId + kind + pid; pid is replaced by 0
    return [{**{k: r.get(k) for k in KEEP}, "pid": 0} for r in rows if isinstance(r, dict) and r.get("sessionId")]


class ClaudeAgentsPoller:
    def __init__(self, emit: Callable[[object], None], interval_s: float = 60.0, argv: Optional[list[str]] = None):
        if argv is not None:
            check_argv(argv)
        self.emit, self.interval_s, self.argv = emit, interval_s, argv
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                rows = read_agents(self.argv)
                if rows:
                    self.emit(rows)
            except (OSError, subprocess.TimeoutExpired):
                pass
            self._stop.wait(self.interval_s)

    def stop(self) -> None:
        self._stop.set()
