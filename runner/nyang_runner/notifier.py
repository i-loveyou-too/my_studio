"""macOS banners for "작업 끝" / "승인 필요" / "작업 실패". Opt-in: Runner --notify.

Reads GET /api/v1/runner/notifications (a local HTTP read, no AI) and shows each new one
with osascript. Title and text go in as argv, never into the script text, so a reply
cannot inject AppleScript. The first run starts after the newest notification instead
of replaying old ones.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Callable, Optional

SCRIPT = ["-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run"]


def osascript_argv(title: str, body: str) -> list[str]:
    return ["osascript", *SCRIPT, "냥's 작업실 · " + title[:80], body[:200]]


class Notifier:
    def __init__(self, server: str, token: str, cursor_path: Path,
                 fetch: Optional[Callable[[int], list]] = None, show: Optional[Callable[[list[str]], None]] = None):
        self.server, self.token = server.rstrip("/"), token
        self.cursor_path = Path(cursor_path)
        self._fetch = fetch or self._http_fetch
        self._show = show or (lambda argv: subprocess.run(argv, check=False, timeout=10))

    @staticmethod
    def available() -> bool:
        return sys.platform == "darwin" and shutil.which("osascript") is not None

    def _http_fetch(self, after: int) -> list:
        req = urllib.request.Request(f"{self.server}/api/v1/runner/notifications?workspace=live&after_seq={after}",
                                     headers={"X-Runner-Token": self.token})
        return json.loads(urllib.request.urlopen(req, timeout=10).read())

    def _cursor(self) -> Optional[int]:
        try:
            return int(self.cursor_path.read_text().strip())
        except (OSError, ValueError):
            return None

    def _save(self, seq: int) -> None:
        self.cursor_path.parent.mkdir(parents=True, exist_ok=True)
        self.cursor_path.write_text(str(seq))
        os.chmod(self.cursor_path, 0o600)

    def poll_once(self) -> int:
        cur = self._cursor()
        items = self._fetch(cur or 0)
        if not items:
            if cur is None:
                self._save(0)
            return 0
        last = max(int(n["seq"]) for n in items)
        if cur is None:  # first start: don't replay history
            self._save(last)
            return 0
        shown = 0
        for n in sorted(items, key=lambda n: n["seq"]):
            self._show(osascript_argv(str(n.get("title", "")), str(n.get("body", ""))))
            shown += 1
        self._save(last)
        return shown
