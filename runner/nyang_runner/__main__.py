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
import time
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


CHAT_CLIS = ("codex", "claude", "agy")


class Api:
    """Small JSON client for the Studio server."""

    def __init__(self, server: str, token: str):
        self.base, self.token = server.rstrip("/") + "/api/v1/runner/", token

    def call(self, path: str, body=None, timeout: float = 10) -> bytes:
        import urllib.request
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        req = urllib.request.Request(f"{self.base}{path}?workspace=live", data=data, method="GET" if body is None else "POST",
                                     headers={"Content-Type": "application/json", "X-Runner-Token": self.token})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(10 * 1024 * 1024 + 1)

    def deliver(self, path: str, body, tries: int = 6) -> bool:
        """Send a result home. A short network break must not lose it; a refusal (4xx) is final."""
        import urllib.error
        for i in range(tries):
            try:
                self.call(path, body, timeout=30)
                return True
            except urllib.error.HTTPError as e:
                if e.code < 500 and e.code not in (408, 429):
                    print(f"[Runner] 서버가 결과를 받지 않았어요 ({path}, {e.code})", flush=True)
                    return False
            except OSError:
                pass
            time.sleep(min(2 ** i * 0.5, 8))
        print(f"[Runner] 서버에 결과를 전하지 못했어요 ({path})", flush=True)
        return False


def hello_loop(api: Api, chat: bool, stop: threading.Event) -> None:
    """Tell Studio this Mac is on, whether it takes chat, and which CLIs are installed. No AI involved."""
    said = None
    while not stop.is_set():
        try:
            api.call("hello", {"chat": chat, "clis": {c: shutil.which(c) is not None for c in CHAT_CLIS}})
            state = "작업실 서버에 연결했어요"
        except OSError as e:
            code = getattr(e, "code", None)
            state = ("Runner 토큰이 서버와 달라요. 토큰을 다시 맞춰 주세요" if code in (401, 403)
                     else f"작업실 서버에 연결하지 못했어요 ({code or type(e).__name__}). 계속 다시 연결해 볼게요")
        if state != said:
            print(f"[Runner] {state}", flush=True)
            said = state
        stop.wait(10.0)


def claude_quota(m: dict) -> dict | None:
    """Claude Code tells how much of the subscription window is used while it works for you
    (rate_limit_event). Turned into the status-line shape the server already reads."""
    info = m.get("rate_limit_info")
    if m.get("type") != "rate_limit_event" or not isinstance(info, dict) or info.get("rateLimitType") not in ("five_hour", "seven_day"):
        return None
    used = info.get("utilization")
    if info.get("status") == "rejected":
        used = 1.0
    if isinstance(used, bool) or not isinstance(used, (int, float)) or not 0 <= used <= 1:
        return None
    return {"rate_limits": {info["rateLimitType"]: {"used_percentage": round(used * 100, 1), "resets_at": info.get("resetsAt")}}}


def chat_loop(a, token: str, stop: threading.Event, on_claude_quota=lambda q: None) -> None:
    """Fetch user-issued chat commands from the local server (free) and run them via the
    ticket-checking Executor. Problems are reported back to the conversation, never retried."""
    from .executor import Executor, TicketBook
    api = Api(a.server, token)

    def post_events(conv: str, run: str, raw: list) -> None:
        for m in raw:
            q = claude_quota(m)
            if q:
                on_claude_quota(q)
        api.deliver("chat-events", {"conversation_id": conv, "run_id": run, "raw": raw})

    def post_local(command_id: str, ok: bool, data, error) -> None:
        api.deliver("local-results", {"command_id": command_id, "ok": ok, "data": data, "error": error})

    ex = Executor(TicketBook(token, Path.home() / ".nyang-studio" / "used-tickets.txt"), post_events, Path(a.attachments),
                  local_emit=post_local, allow_claude_transcripts=a.allow_claude_transcripts,
                  worktree_base=Path(a.worktrees), fetch_attachment=lambda sha: api.call(f"attachments/{sha}", timeout=60),
                  allowed_roots=[Path(r) for r in a.roots])

    def read_models() -> None:
        try:
            models = ex.read_codex_models()
            if models:
                api.deliver("codex-models", models)
        except Exception as e:  # noqa: BLE001 — the picker then offers the account default only
            print(f"[Runner] Codex 모델 목록을 읽지 못했어요: {str(e)[:200]}", flush=True)
    if shutil.which("codex"):
        threading.Thread(target=read_models, daemon=True).start()
    while not stop.is_set():
        try:
            cmds = json.loads(api.call("commands"))
        except (OSError, ValueError):
            cmds = []
        for c in cmds if isinstance(cmds, list) else []:
            ex.submit(c)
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
    from .executor import drop_api_keys
    for name in drop_api_keys():
        print(f"{name}은(는) 쓰지 않아요. 구독 로그인으로만 일해요 (API 과금 막음)", flush=True)
    fwd = Forwarder(a.server, token)
    # a new stream name per start: batch numbers begin again, and the server drops numbers it already saw
    boot = format(int(time.time()), "x")
    spools = {p: Spool(Path(a.spool).with_name(f"spool-{p}.jsonl"), stream=f"{os.uname().nodename}/{p}/{boot}")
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
    threading.Thread(target=hello_loop, args=(Api(a.server, token), a.chat, stop), daemon=True).start()
    if a.chat:
        threading.Thread(target=chat_loop, args=(a, token, stop, lambda q: spools["claude_code"].put("claude_code", q)),
                         daemon=True).start()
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
    print("냥's 작업실 Runner 실행 중: " + ("채팅 켜짐. 내가 화면에서 보낸 것만 실행해요" if a.chat else
          "보기만 해요. 채팅도 하려면 --chat을 붙여 다시 켜 주세요") + " (Ctrl+C로 종료)", flush=True)
    stop.wait()
    for p in parts:
        p.stop()


if __name__ == "__main__":
    main()
