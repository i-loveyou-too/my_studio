"""Localhost receiver for Claude Code ``http`` hooks.

Bound to 127.0.0.1 only. Every request must carry the X-Nyang-Token header that the
Runner put into the session-scoped ``--settings`` JSON. Body size is capped. The
payload is passed to the spool as-is; the server-side adapter drops content fields.
For defence in depth we also strip prompt / tool_input / tool_response here.
"""
from __future__ import annotations

import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

MAX_BODY = 256 * 1024
DROP = ("prompt", "tool_input", "tool_response", "last_assistant_message", "transcript_path")


def strip_content(h: dict) -> dict:
    out = {k: v for k, v in h.items() if k not in DROP}
    ti = h.get("tool_input")
    if h.get("tool_name") == "Bash" and isinstance(ti, dict):
        # keep only whether it looks like a test run, not the command itself
        cmd = str(ti.get("command", ""))
        out["tool_input"] = {"command": "pytest" if any(t in cmd for t in ("test", "pytest", "jest", "vitest")) else ""}
    return out


def make_server(port: int, token: str, on_hook: Callable[[dict], None]) -> ThreadingHTTPServer:
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # keep stdout quiet; no payload logging
            pass

        def do_POST(self):
            got = self.headers.get("X-Nyang-Token", "")
            if not hmac.compare_digest(got, token):
                self.send_response(401); self.end_headers(); return
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                self.send_response(413); self.end_headers(); return
            try:
                body = json.loads(self.rfile.read(n))
                assert isinstance(body, dict) and "hook_event_name" in body
            except Exception:
                self.send_response(400); self.end_headers(); return
            on_hook(strip_content(body))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")  # no decision: never blocks or approves on the user's behalf

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    return srv


def serve_in_thread(srv: ThreadingHTTPServer) -> threading.Thread:
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return t
