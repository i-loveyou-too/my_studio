"""Run:  cd runner && python3 -s -m nyang_runner --server http://127.0.0.1:8787   (token from ~/.nyang-studio/runner-token)

Read-only observe mode. Starts only the parts whose CLI is installed. Nothing is installed
and no user setting is changed. It never starts a model turn: it only re-reads free
status calls (Codex thread/list + rateLimits, `agy usage --json`, `claude agents --json`)
and receives Claude Code hooks from sessions the user starts for their own work with the
session-scoped settings printed by ``--print-claude-settings``.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import threading
from pathlib import Path

from .agy_poller import AgyPoller
from .claude_agents_poller import ClaudeAgentsPoller
from .codex_bridge import CodexBridge
from .forwarder import Forwarder
from .hook_server import make_server, serve_in_thread
from .spool import Spool

HOOK_EVENTS = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
               "PermissionRequest", "PermissionDenied", "Notification", "SubagentStart", "SubagentStop",
               "Stop", "StopFailure", "Interrupt", "PreCompact", "PostCompact", "SessionEnd"]


def claude_settings(port: int) -> dict:
    h = {"type": "http", "url": f"http://127.0.0.1:{port}/hook", "timeout": 5,
         "headers": {"X-Nyang-Token": "$NYANG_HOOK_TOKEN"}, "allowedEnvVars": ["NYANG_HOOK_TOKEN"]}
    return {"hooks": {e: [{"hooks": [h]}] for e in HOOK_EVENTS}}


def chat_loop(a, token: str, stop: threading.Event) -> None:
    """Fetch user-issued chat commands from the local server (free) and run them via the
    ticket-checking Executor. Refused commands are reported back, never retried."""
    import urllib.request

    from .executor import Executor, Refused, TicketBook

    def post_events(conv: str, run: str, raw: list) -> None:
        body = json.dumps({"conversation_id": conv, "run_id": run, "raw": raw}).encode()
        req = urllib.request.Request(a.server.rstrip("/") + "/api/v1/runner/chat-events?workspace=live", data=body,
                                     method="POST", headers={"Content-Type": "application/json", "X-Runner-Token": token})
        try:
            urllib.request.urlopen(req, timeout=10).read()
        except OSError:
            pass

    def post_local(command_id: str, ok: bool, data, error) -> None:
        body = json.dumps({"command_id": command_id, "ok": ok, "data": data, "error": error}, ensure_ascii=False).encode()
        req = urllib.request.Request(a.server.rstrip("/") + "/api/v1/runner/local-results?workspace=live", data=body,
                                     method="POST", headers={"Content-Type": "application/json", "X-Runner-Token": token})
        try:
            urllib.request.urlopen(req, timeout=30).read()
        except OSError:
            pass

    def fetch_attachment(sha: str) -> bytes:
        req = urllib.request.Request(a.server.rstrip("/") + f"/api/v1/runner/attachments/{sha}?workspace=live",
                                     headers={"X-Runner-Token": token})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read(10 * 1024 * 1024 + 1)

    from .executor import LOCAL
    ex = Executor(TicketBook(token, Path.home() / ".nyang-studio" / "used-tickets.txt"), post_events, Path(a.attachments),
                  local_emit=post_local, allow_claude_transcripts=a.allow_claude_transcripts,
                  worktree_base=Path(a.worktrees), fetch_attachment=fetch_attachment,
                  allowed_roots=[Path(r) for r in a.roots])
    url = a.server.rstrip("/") + "/api/v1/runner/commands?workspace=live"
    while not stop.is_set():
        try:
            req = urllib.request.Request(url, headers={"X-Runner-Token": token})
            cmds = json.loads(urllib.request.urlopen(req, timeout=10).read())
        except OSError:
            cmds = []
        for c in cmds:
            try:
                ex.execute(c)
            except Refused as e:
                if c.get("command_type") in LOCAL:
                    post_local(c.get("id", ""), False, None, f"Runner refused: {e}")
                else:
                    post_events(c.get("conversation_id", ""), c.get("run_id", ""),
                                [{"jsonrpc": "2.0", "method": "error", "params": {"error": {"message": f"Runner refused: {e}"}}}])
        stop.wait(2.0)


def _check_server_url(url: str) -> None:
    """A remote server must be HTTPS (the token and your files travel over it)."""
    from urllib.parse import urlparse
    u = urlparse(url)
    if u.scheme == "https":
        return
    if u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1"):
        return
    raise SystemExit(f"{url}: 바깥 서버는 https:// 주소만 써요")


def _token_from_file() -> str:
    f = Path(os.environ.get("NYANG_RUNNER_TOKEN_FILE") or Path.home() / ".nyang-studio" / "runner-token")
    if f.stat().st_mode & 0o077:
        raise SystemExit(f"{f}: 다른 사용자가 읽을 수 있어요. chmod 600 {f} 후 다시 실행해 주세요")
    return f.read_text().strip()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://127.0.0.1:8787")
    ap.add_argument("--hook-port", type=int, default=47321)
    ap.add_argument("--spool", default=str(Path.home() / ".nyang-studio" / "spool.jsonl"))
    ap.add_argument("--quota-interval", type=float, default=300.0)
    ap.add_argument("--print-claude-settings", action="store_true")
    ap.add_argument("--chat", action="store_true",
                    help="also run chat commands the user sent from Studio (each one needs a one-time ticket)")
    ap.add_argument("--attachments", default=str(Path.home() / ".nyang-studio" / "data" / "live" / "attachments"))
    ap.add_argument("--notify", action="store_true", help="show macOS banners for 작업 끝 / 승인 필요 (no AI)")
    ap.add_argument("--allow-claude-transcripts", action="store_true",
                    help="let Studio import Claude Code conversations from ~/.claude/projects when you press 가져오기")
    ap.add_argument("--worktrees", default=str(Path.home() / ".nyang-studio" / "worktrees"))
    ap.add_argument("--roots", nargs="*", default=[],
                    help="only run chat commands inside these folders on this Mac (recommended with a remote server)")
    a = ap.parse_args()
    if a.print_claude_settings:
        print(json.dumps(claude_settings(a.hook_port)))
        return
    token = os.environ.get("NYANG_RUNNER_TOKEN") or _token_from_file()
    _check_server_url(a.server)
    hook_token = os.environ.get("NYANG_HOOK_TOKEN", "")
    fwd = Forwarder(a.server, token)
    spools = {p: Spool(Path(a.spool).with_name(f"spool-{p}.jsonl"), stream=f"{os.uname().nodename}/{p}")
              for p in ("codex", "claude_code", "antigravity")}
    stop = threading.Event()
    parts = []
    if shutil.which("codex"):
        b = CodexBridge(lambda m: spools["codex"].put("codex", m), quota_interval_s=a.quota_interval)
        b.start(); parts.append(b)
    if shutil.which("agy"):
        g = AgyPoller(lambda u: spools["antigravity"].put("antigravity", u), interval_s=a.quota_interval)
        g.start(); parts.append(g)
    if shutil.which("claude"):
        c = ClaudeAgentsPoller(lambda rows: spools["claude_code"].put("claude_code", rows))
        c.start(); parts.append(c)
    if hook_token:
        srv = make_server(a.hook_port, hook_token, lambda h: spools["claude_code"].put("claude_code", h))
        serve_in_thread(srv)

    def flush_loop():
        while not stop.is_set():
            for s in spools.values():
                s.flush(fwd)
            stop.wait(2.0)

    threading.Thread(target=flush_loop, daemon=True).start()
    if a.chat:
        threading.Thread(target=chat_loop, args=(a, token, stop), daemon=True).start()
    if a.notify:
        from .notifier import Notifier
        if Notifier.available():
            n = Notifier(a.server, token, Path.home() / ".nyang-studio" / "notify-cursor")

            def notify_loop():
                while not stop.is_set():
                    try:
                        n.poll_once()
                    except OSError:
                        pass
                    stop.wait(3.0)
            threading.Thread(target=notify_loop, daemon=True).start()
        else:
            print("알림: macOS가 아니라서 배너를 끕니다")
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    print("냥's 작업실 Runner: 관찰 모드로 실행 중 (Ctrl+C로 종료)")
    stop.wait()
    for p in parts:
        p.stop()


if __name__ == "__main__":
    main()
