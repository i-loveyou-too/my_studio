"""Polls ``agy usage --json`` only. Observed on the user's Mac (agy 1.6.5): num_turns 0 and
zero tokens, so it spends no quota. Any other argv is refused (user rule 2026-12-29)."""
from __future__ import annotations

import json
import subprocess
import threading
from typing import Callable, Optional


USAGE_ARGV = ["agy", "usage", "--json"]


def check_argv(argv: list[str]) -> None:
    """Tests may point argv[0] at a fake binary, but the arguments must stay `usage --json`."""
    if list(argv[-2:]) != USAGE_ARGV[1:] or any(a in ("-p", "--print", "--prompt", "acp", "-i") for a in argv):
        raise PermissionError("agy poller only runs `agy usage --json`")


def read_usage(argv: Optional[list[str]] = None, timeout: float = 30) -> object:
    argv = argv or USAGE_ARGV
    check_argv(argv)
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        return {"error": f"exit {p.returncode}", "unavailable": (p.stderr or "")[:200]}
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return {"error": "not_json"}


class AgyPoller:
    def __init__(self, emit: Callable[[object], None], interval_s: float = 300.0, argv: Optional[list[str]] = None):
        if argv is not None:
            check_argv(argv)
        self.emit, self.interval_s, self.argv = emit, interval_s, argv
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.emit(read_usage(self.argv))
            except (OSError, subprocess.TimeoutExpired) as e:
                self.emit({"error": type(e).__name__})
            self._stop.wait(self.interval_s)

    def stop(self) -> None:
        self._stop.set()
