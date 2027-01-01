"""Chat executor on the Mac: runs a model command ONLY with a valid one-time ticket.

User rule (2026-12-29): models are called only on the user's own instruction or approval.
The server mints a ticket per user click; this executor checks, before touching any
provider:
  1. HMAC signature with the paired Runner token,
  2. not expired, never used before (used ids persisted on disk),
  3. the payload is byte-for-byte what the ticket covers (sha256),
  4. the command only uses methods/flags allowed for its type (defense in depth).
Free commands (interrupt) need no ticket. Nothing here runs on its own schedule except
fetching commands from the local server, which costs nothing.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import queue
import re
import signal
import subprocess
import sys
import threading
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

Emit = Callable[[str, str, list], None]  # (conversation_id, run_id, raw messages)
LocalEmit = Callable[[str, bool, Any, Optional[str]], None]  # (command_id, ok, data, error)

# Local commands read an existing conversation or manage a git worktree. No model runs.
LOCAL = {"import_list", "import_read", "worktree_add", "worktree_diff", "worktree_remove"}
LOCAL_TRANSPORTS = {"codex_read", "claude_transcripts", "agy_cli", "git"}
CODEX_READ_METHODS = {"import_list": {"thread/list"}, "import_read": {"thread/read"}}
CLAUDE_SESSION_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CODEX_THREAD_ID = re.compile(r"^[A-Za-z0-9_\-]{1,80}$")
SHORT = re.compile(r"^[0-9a-f]{8}$")
SHA = re.compile(r"^[0-9a-f]{40}$")

TICKET_KEYS = ("id", "user_action_id", "conversation_id", "command_type", "payload_sha256", "expires_at")
FREE = {"interrupt"}
CODEX_METHODS = {"start_turn": {"thread/start", "thread/resume", "turn/start"}, "steer": {"turn/steer"},
                 "interrupt": {"turn/interrupt"}}
ACP_METHODS = {"start_turn": {"initialize", "session/new", "session/load", "session/prompt"}}
CLAUDE_FORBIDDEN = {"--dangerously-skip-permissions", "bypassPermissions", "--allow-dangerously-skip-permissions"}
AGY_FORBIDDEN = {"--dangerously-skip-permissions", "auto"}


# Chat must run on the user's own subscription sign-in. With one of these set, a CLI would
# quietly switch to pay-per-use API billing, so the Runner never hands them to its children.
API_BILLING_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
                   "CLAUDE_CODE_USE_FOUNDRY", "OPENAI_API_KEY", "CODEX_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
                   "GOOGLE_GENAI_USE_VERTEXAI")
RUNNER_SECRETS = ("NYANG_RUNNER_TOKEN", "NYANG_HOOK_TOKEN")
# Claude "이번 작업 동안 계속 승인": only these rule kinds, and only for the running session.
CLAUDE_SESSION_RULES = {"addRules", "setMode", "addDirectories"}
CLAUDE_BEHAVIORS = {"allow", "allow_session", "deny"}


def drop_api_keys(env: Any = None) -> list[str]:
    """Remove pay-per-use API settings from an environment (default: this process). Returns the names."""
    env = os.environ if env is None else env
    return [k for k in API_BILLING_ENV if env.pop(k, None) is not None]


def child_env() -> dict[str, str]:
    env = dict(os.environ)
    drop_api_keys(env)
    for k in RUNNER_SECRETS:
        env.pop(k, None)
    return env


class Refused(PermissionError):
    pass


class ProviderError(RuntimeError):
    """The provider's CLI answered with an error or stopped. The text is shown to the user."""


def _digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def claude_session_rules(suggestions: Any) -> list[dict]:
    """Claude's own "always allow" suggestions, kept to this running session (never saved to settings files)."""
    out = []
    for r in suggestions if isinstance(suggestions, list) else []:
        if not isinstance(r, dict) or r.get("type") not in CLAUDE_SESSION_RULES:
            continue
        if r["type"] == "setMode" and r.get("mode") != "acceptEdits":
            continue
        if r["type"] == "addRules" and r.get("behavior") != "allow":
            continue
        out.append({**r, "destination": "session"})
    return out


class TicketBook:
    def __init__(self, secret: str, used_path: Path):
        self.secret = secret
        self.used_path = Path(used_path)
        self.used_path.parent.mkdir(parents=True, exist_ok=True)
        self.used = set(self.used_path.read_text().split()) if self.used_path.exists() else set()
        self._lock = threading.Lock()

    def check(self, cmd: dict) -> None:
        ctype = cmd.get("command_type")
        if ctype in FREE:
            return
        t = cmd.get("ticket") or {}
        body = {k: t.get(k) for k in TICKET_KEYS}
        want = hmac.new(self.secret.encode(), json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest()
        if not t or not hmac.compare_digest(str(t.get("signature", "")), want):
            raise Refused("no valid ticket: this command did not come from a user action")
        if t["command_type"] != ctype or t["conversation_id"] != cmd.get("conversation_id"):
            raise Refused("ticket is for another command")
        if t["payload_sha256"] != _digest(cmd.get("payload") or {}):
            raise Refused("command changed after the user's action")
        if datetime.now(timezone.utc) > datetime.fromisoformat(t["expires_at"]):
            raise Refused("ticket expired")
        with self._lock:
            if t["id"] in self.used:
                raise Refused("ticket already used")
            self.used.add(t["id"])
            with open(self.used_path, "a") as f:
                f.write(t["id"] + "\n")
            os.chmod(self.used_path, 0o600)


def check_shape(cmd: dict) -> None:
    ctype, p = cmd["command_type"], cmd.get("payload") or {}
    tr = p.get("transport")
    if (ctype in LOCAL) != (tr in LOCAL_TRANSPORTS):
        raise Refused(f"{ctype} cannot use transport {tr}")
    if tr == "codex_read":
        steps = p.get("steps") or []
        if len(steps) != 1 or steps[0].get("method") not in CODEX_READ_METHODS.get(ctype, set()):
            raise Refused("codex read: only thread/list or thread/read")
        if ctype == "import_read" and not CODEX_THREAD_ID.match(str((steps[0].get("params") or {}).get("threadId", ""))):
            raise Refused("codex read: bad thread id")
        return
    if tr == "claude_transcripts":
        if p.get("op") != ctype.split("_")[1]:
            raise Refused("claude transcripts: op mismatch")
        if ctype == "import_read" and not CLAUDE_SESSION_ID.match(str(p.get("session_id", ""))):
            raise Refused("claude transcripts: bad session id")
        return
    if tr == "agy_cli":
        if ctype != "import_list" or p.get("argv") != ["agy", "conversations", "list"]:
            raise Refused("agy: only `agy conversations list`")
        return
    if tr == "git":
        if p.get("op") != ctype or not str(p.get("repo", "")).startswith("/"):
            raise Refused("git: bad op or repo")
        if ctype == "worktree_add" and (not SHORT.match(str(p.get("name", ""))) or p.get("branch") != f"nyang/{p.get('name')}"
                                        or p.get("base") != "HEAD"):
            raise Refused("git: bad worktree name")
        if ctype in ("worktree_diff", "worktree_remove") and (not str(p.get("path", "")).startswith("/")
                                                              or not SHA.match(str(p.get("base_sha", "")))):
            raise Refused("git: bad worktree path")
        return
    if tr == "codex_app_server":
        for s in p.get("steps", []):
            if s.get("method") not in CODEX_METHODS.get(ctype, set()):
                raise Refused(f"{s.get('method')} not allowed for {ctype}")
            prm = s.get("params") or {}
            if prm.get("approvalPolicy") == "never" or prm.get("sandbox") == "danger-full-access":
                raise Refused("unsafe codex settings")
        if "respond" in p and ctype != "approval_response":
            raise Refused("respond only for approval_response")
    elif tr == "claude_print_stream":
        argv = p.get("argv")
        if argv is not None:
            if ctype != "start_turn" or argv[:2] != ["claude", "-p"] or set(argv) & CLAUDE_FORBIDDEN:
                raise Refused("claude argv not allowed")
        if "signal" in p and ctype != "interrupt":
            raise Refused("signal only for interrupt")
        if "respond" in p and (ctype != "approval_response" or set(p) != {"transport", "respond"}
                               or p["respond"].get("behavior") not in CLAUDE_BEHAVIORS):
            raise Refused("claude: bad approval answer")
    elif tr == "agy_acp":
        if p.get("argv") and (p["argv"] != ["agy", "acp"] or set(p["argv"]) & AGY_FORBIDDEN):
            raise Refused("agy argv not allowed")
        for s in p.get("steps", []):
            if s.get("method") not in ACP_METHODS.get(ctype, set()):
                raise Refused(f"{s.get('method')} not allowed for {ctype}")
        if "notify" in p and (ctype != "interrupt" or p["notify"].get("method") != "session/cancel"):
            raise Refused("only session/cancel may be sent as a notification")
        if "respond" in p and ctype != "approval_response":
            raise Refused("respond only for approval_response")
    else:
        raise Refused(f"unknown transport {tr}")


class _Tail:
    """Last lines of a child's stderr, to explain why it stopped."""

    def __init__(self, stream):
        self.lines: deque[str] = deque(maxlen=8)
        self._t = threading.Thread(target=self._read, args=(stream,), daemon=True)
        self._t.start()

    def _read(self, stream):
        for line in stream:
            if line.strip():
                self.lines.append(line.strip()[:300])

    def text(self) -> str:
        self._t.join(1)
        return "\n".join(self.lines)[-600:]


class _JsonRpcProc:
    """One provider process (codex app-server / agy acp) per conversation."""

    def __init__(self, argv: list[str], cwd: Optional[str], on_msg: Callable[[dict], None],
                 on_exit: Optional[Callable[["_JsonRpcProc"], None]] = None, answers: frozenset[str] = frozenset()):
        self.p = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, bufsize=1, env=child_env())
        self.name = argv[0]
        self.err = _Tail(self.p.stderr)
        self.on_msg, self.on_exit = on_msg, on_exit
        self.answers = answers  # provider → Studio requests the user can answer
        self._next = 1000
        self._lock = threading.Lock()
        self._waiters: dict[int, threading.Event] = {}
        self._results: dict[int, dict] = {}
        self.ready = False
        self.session: Optional[str] = None
        self.muted = False  # true while a saved session is replayed (its old text is already shown)
        threading.Thread(target=self._read, daemon=True).start()

    def alive(self) -> bool:
        return self.p.poll() is None

    def _read(self):
        for line in self.p.stdout:
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(m, dict):
                continue
            mid = m.get("id")
            reply = "method" not in m and ("result" in m or "error" in m)
            if reply and "error" in m:
                pass  # the waiting request reports it
            elif "method" in m and mid is not None and m["method"] not in self.answers:
                self._decline(mid, m["method"])  # an unanswered request would hang the turn forever
            elif not (self.muted and "method" in m and mid is None):
                self.on_msg(m)
            if reply and mid in self._waiters:
                self._results[mid] = m
                self._waiters.pop(mid).set()
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.terminate()
        for ev in list(self._waiters.values()):
            ev.set()
        if self.on_exit:
            self.on_exit(self)

    def _decline(self, mid: Any, method: str) -> None:
        try:
            self.write({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"{method} is not supported here"}})
        except (OSError, ValueError):
            pass

    def write(self, m: dict):
        with self._lock:
            self.p.stdin.write(json.dumps(m) + "\n")
            self.p.stdin.flush()

    def died(self) -> ProviderError:
        return ProviderError(self.err.text() or f"{self.name}이(가) 도중에 꺼졌어요 (종료 코드 {self.p.poll()})")

    def request(self, method: str, params: dict, timeout: float = 60) -> dict:
        with self._lock:
            self._next += 1
            mid = self._next
            ev = threading.Event()
            self._waiters[mid] = ev
        try:
            self.write({"jsonrpc": "2.0", "id": mid, "method": method, "params": params})
        except (OSError, ValueError):
            raise self.died()
        if not ev.wait(timeout):
            self._waiters.pop(mid, None)
            raise ProviderError(f"{self.name}이(가) {int(timeout)}초 동안 답하지 않았어요 ({method})")
        res = self._results.pop(mid, None)
        if res is None:
            raise self.died()
        if "error" in res:
            e = res["error"] or {}
            raise ProviderError(str(e.get("message") if isinstance(e, dict) else e)[:500] or method)
        return res

    def notify(self, method: str, params: Optional[dict] = None):
        m = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            m["params"] = params
        self.write(m)

    def stop(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        self.p.terminate()


CODEX_ANSWERS = frozenset({"item/commandExecution/requestApproval", "item/fileChange/requestApproval"})
AGY_ANSWERS = frozenset({"session/request_permission"})


def _ends_turn(m: dict) -> bool:
    """Does this provider message end the running turn?"""
    if m.get("method") == "turn/completed" or m.get("type") == "result":
        return True
    if m.get("method") == "error" and not (m.get("params") or {}).get("willRetry"):
        return True
    return "method" not in m and isinstance(m.get("result"), dict) and "stopReason" in m["result"]


class Executor:
    def __init__(self, book: TicketBook, emit: Emit, attachments_dir: Path,
                 argv_override: Optional[dict[str, list[str]]] = None, local_emit: Optional[LocalEmit] = None,
                 allow_claude_transcripts: bool = False, claude_home: Optional[Path] = None,
                 worktree_base: Optional[Path] = None, fetch_attachment: Optional[Callable[[str], bytes]] = None,
                 allowed_roots: Optional[list[Path]] = None):
        self.book, self.emit, self.att_dir = book, emit, Path(attachments_dir)
        self.argv = {"codex": ["codex", "app-server"], "agy": ["agy", "acp"], "agy_cli": ["agy"], "git": ["git"]}
        self.argv.update(argv_override or {})
        self.local_emit = local_emit or (lambda *a: None)
        self.allow_claude_transcripts = allow_claude_transcripts
        self.claude_home = Path(claude_home or Path.home() / ".claude")
        self.worktree_base = Path(worktree_base or Path.home() / ".nyang-studio" / "worktrees")
        self.fetch_attachment = fetch_attachment
        self.allowed_roots = [Path(r).expanduser().resolve() for r in (allowed_roots or [])]
        self.codex: dict[str, _JsonRpcProc] = {}
        self.acp: dict[str, _JsonRpcProc] = {}
        self.claude: dict[str, subprocess.Popen] = {}
        self.run_of: dict[str, str] = {}
        self.active: set[str] = set()     # conversations with a turn running right now
        self.stopping: set[str] = set()   # … that the user asked to stop
        self.over: dict[str, str] = {}    # conversation → last run whose end was reported
        self.turn: dict[str, str] = {}    # conversation → running Codex turn id
        self.claude_asks: dict[str, dict[str, dict]] = {}  # conversation → request id → what Claude asked
        self._queues: dict[str, queue.Queue] = {}
        self._qlock = threading.Lock()

    # ------------------------------------------------------------ entry
    def execute(self, cmd: dict) -> None:
        check_shape(cmd)       # shape first: a bad command is refused without burning a ticket
        self._check_roots(cmd)
        if cmd["payload"]["transport"] == "claude_transcripts" and not self.allow_claude_transcripts:
            raise Refused("Claude Code 대화 기록 읽기는 Runner를 --allow-claude-transcripts로 켰을 때만 해요")
        self.book.check(cmd)   # then the one-time ticket
        if cmd["command_type"] in LOCAL:
            try:
                data = getattr(self, f"_local_{cmd['payload']['transport']}")(cmd)
                self.local_emit(cmd["id"], True, data, None)
            except Refused:
                raise
            except Exception as e:  # report, never retry
                self.local_emit(cmd["id"], False, None, f"{type(e).__name__}: {str(e)[:300]}")
            return
        conv, ctype = cmd["conversation_id"], cmd["command_type"]
        if ctype == "start_turn":
            self.run_of[conv] = cmd["run_id"]
            self.active.add(conv)
            self.stopping.discard(conv)
        else:
            self.run_of.setdefault(conv, cmd["run_id"])
        if ctype == "interrupt":
            if conv not in self.active:
                self._say(conv, "interrupted")  # nothing is running here: unlock the conversation
                return
            self.stopping.add(conv)
        getattr(self, f"_{cmd['payload']['transport']}")(conv, cmd)

    def submit(self, cmd: dict) -> None:
        """Run one command in its conversation's own line: order is kept inside a conversation and
        one friend's slow or broken CLI never holds up another friend."""
        key = str(cmd.get("conversation_id") or "local")
        with self._qlock:
            q = self._queues.get(key)
            if q is None:
                q = self._queues[key] = queue.Queue()
                threading.Thread(target=self._work, args=(q,), daemon=True).start()
        q.put(cmd)

    def _work(self, q: queue.Queue) -> None:
        while True:
            self.run_reported(q.get())

    def run_reported(self, cmd: dict) -> None:
        """Execute and, on any problem, tell the user in the conversation. Never runs a command twice."""
        try:
            self.execute(cmd)
        except Exception as e:  # noqa: BLE001 — every failure must reach the screen
            text = self._reason(e)
            print(f"[Runner] {cmd.get('command_type')}: {text}", file=sys.stderr, flush=True)
            if cmd.get("command_type") in LOCAL:
                self.local_emit(cmd.get("id", ""), False, None, text)
                return
            conv = cmd.get("conversation_id", "")
            self.run_of.setdefault(conv, cmd.get("run_id", ""))
            if cmd.get("command_type") == "start_turn":
                if self.over.get(conv) != cmd.get("run_id"):  # else its end was already reported
                    self.run_of[conv] = cmd.get("run_id", "")
                    self._fail(conv, text, force=True)
            else:
                self._say(conv, "notice", text)

    @staticmethod
    def _reason(e: Exception) -> str:
        if isinstance(e, FileNotFoundError):
            name = Path(str(e.filename or "")).name
            return f"cli_missing: {name}" if name in ("codex", "claude", "agy") else f"파일이나 폴더가 없어요: {e.filename}"
        if isinstance(e, Refused):
            return f"Runner refused: {e}"
        return str(e)[:600] or type(e).__name__

    # Runner's own notes to the conversation, next to the provider's raw messages
    def _say(self, conv: str, kind: str, message: str = "") -> None:
        self.emit(conv, self.run_of.get(conv, ""), [{"nyang_runner": kind, "message": message}])

    def _fail(self, conv: str, message: str, force: bool = False) -> None:
        if conv not in self.active and not force:
            return
        self.active.discard(conv)
        self.over[conv] = self.run_of.get(conv, "")
        self.claude_asks.pop(conv, None)
        stopped = conv in self.stopping
        self.stopping.discard(conv)
        self._say(conv, "interrupted" if stopped else "failed", "" if stopped else message)

    def _forward(self, conv: str) -> Callable[[dict], None]:
        def on_msg(m: dict) -> None:
            if m.get("type") == "system" and m.get("subtype") == "init":
                self.active.add(conv)  # Claude goes on with an extra instruction it had queued
            elif m.get("method") == "turn/started":
                self.turn[conv] = ((m.get("params") or {}).get("turn") or {}).get("id") or ""
            if _ends_turn(m):
                self.active.discard(conv)
                self.over[conv] = self.run_of.get(conv, "")
                if conv in self.stopping:
                    self.stopping.discard(conv)
                    if m.get("type") == "result" and (m.get("is_error") or m.get("subtype") != "success"):
                        self._say(conv, "interrupted")  # Claude reports a stop as an error
                        return
            self.emit(conv, self.run_of.get(conv, ""), [m])
        return on_msg

    def _exited(self, conv: str, book: dict[str, _JsonRpcProc]) -> Callable[[_JsonRpcProc], None]:
        def on_exit(proc: _JsonRpcProc) -> None:
            if book.get(conv) is proc:
                book.pop(conv, None)
                self._fail(conv, str(proc.died()))
        return on_exit

    # ------------------------------------------------------------ Codex
    def read_codex_models(self) -> list[dict]:
        """`model/list` (a free read, no turn) so the screen can offer the models of this subscription."""
        proc = _JsonRpcProc(self.argv["codex"], None, lambda m: None)
        try:
            proc.request("initialize", {"clientInfo": {"name": "nyang_studio", "title": "냥's 작업실", "version": "0.5.0"}})
            proc.notify("initialized")
            data = (proc.request("model/list", {}).get("result") or {}).get("data")
            return [m for m in data if isinstance(m, dict)] if isinstance(data, list) else []
        finally:
            proc.stop()

    def _codex_app_server(self, conv: str, cmd: dict) -> None:
        p = cmd["payload"]
        proc = self.codex.get(conv)
        if proc is not None and not proc.alive():
            proc = None
        if proc is None:
            if cmd["command_type"] != "start_turn":
                raise ProviderError("진행 중인 작업이 없어요")
            proc = _JsonRpcProc(self.argv["codex"], None, self._forward(conv), self._exited(conv, self.codex), CODEX_ANSWERS)
            self.codex[conv] = proc
        if not proc.ready:
            proc.request("initialize", {"clientInfo": {"name": "nyang_studio", "title": "냥's 작업실", "version": "0.5.0"}})
            proc.notify("initialized")
            proc.ready = True
        if "respond" in p:
            proc.write({"jsonrpc": "2.0", **p["respond"]})
            return
        thread_id = None
        for s in self._fill_files(p["steps"]):
            params = json.loads(json.dumps(s["params"]).replace("{THREAD_ID}", thread_id or "{THREAD_ID}"))
            if s["method"] == "turn/interrupt":  # a quick stop: the server may not know these ids yet
                params = {"threadId": params.get("threadId") or proc.session, "turnId": params.get("turnId") or self.turn.get(conv)}
            res = proc.request(s["method"], params)
            thread_id = ((res.get("result") or {}).get("thread") or {}).get("id") or thread_id
            proc.session = thread_id or proc.session

    # ------------------------------------------------------------ Claude Code
    def _local_file(self, sha: str) -> Path:
        """The Runner's own copy of an attachment: from its folder, or downloaded from the server
        by sha256 (server setup). The content must match the sha the user's ticket covers."""
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise Refused("bad attachment id")
        for f in self.att_dir.glob(f"{sha[:16]}-*"):
            if hashlib.sha256(f.read_bytes()).hexdigest() == sha:
                return f
        if self.fetch_attachment is None:
            raise Refused("attachment missing or changed")
        data = self.fetch_attachment(sha)
        if hashlib.sha256(data).hexdigest() != sha:
            raise Refused("attachment missing or changed")
        self.att_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.att_dir, 0o700)
        f = self.att_dir / f"{sha[:16]}-file"
        f.write_bytes(data)
        os.chmod(f, 0o600)
        return f

    def _fill_files(self, obj: Any) -> Any:
        s = json.dumps(obj)
        for tag in ("{FILE_BASE64:", "{FILE_PATH:"):
            while tag in s:
                i = s.index(tag)
                j = s.index("}", i)
                f = self._local_file(s[i + len(tag):j])
                val = base64.b64encode(f.read_bytes()).decode() if tag == "{FILE_BASE64:" else json.dumps(str(f))[1:-1]
                s = s[:i] + val + s[j + 1:]
        s = s.replace("{ATT_DIR}", json.dumps(str(self.att_dir))[1:-1])
        return json.loads(s)

    def _check_roots(self, cmd: dict) -> None:
        """Mac-side limit: work only inside folders the user listed with --roots (if given)."""
        if not self.allowed_roots:
            return
        p = cmd.get("payload") or {}
        dirs = [p.get("cwd"), p.get("repo")]
        for st in p.get("steps") or []:
            dirs.append((st.get("params") or {}).get("cwd"))
        for d in [x for x in dirs if x]:
            real = Path(d).expanduser().resolve()
            if not any(real == r or r in real.parents for r in self.allowed_roots):
                raise Refused(f"{d} is outside the folders allowed on this Mac (--roots)")

    def _claude_write(self, conv: str, msgs: list[dict]) -> None:
        proc = self.claude.get(conv)
        if not proc or proc.poll() is not None or proc.stdin.closed:
            raise ProviderError("진행 중인 작업이 없어요")
        try:
            for m in msgs:
                proc.stdin.write(json.dumps(m, ensure_ascii=False) + "\n")
            proc.stdin.flush()
        except (OSError, ValueError):
            pass  # it stopped while we were writing: its reader reports why

    def _claude_print_stream(self, conv: str, cmd: dict) -> None:
        p = cmd["payload"]
        if "signal" in p:
            proc = self.claude.get(conv)
            if proc and proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            return
        if "respond" in p:
            self._claude_answer(conv, p["respond"])
            return
        if "argv" in p:
            argv = self.argv.get("claude", ["claude"]) + self._fill_files(p["argv"][1:])  # tests swap the binary only
            cwd = p.get("cwd")
            if cwd and not Path(cwd).is_dir():
                raise ProviderError(f"작업 폴더가 이 Mac에 없어요: {cwd}")
            stdin = self._fill_files(p.get("stdin_ndjson", []))
            proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, bufsize=1, env=child_env())
            self.claude[conv] = proc
            self.claude_asks[conv] = {}
            threading.Thread(target=self._claude_read, args=(conv, proc, _Tail(proc.stderr)), daemon=True).start()
            self._claude_write(conv, stdin)
            return
        self._claude_write(conv, self._fill_files(p.get("stdin_ndjson", [])))

    def _claude_read(self, conv: str, proc: subprocess.Popen, err: _Tail) -> None:
        forward = self._forward(conv)
        for line in proc.stdout:
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(m, dict):
                continue
            if m.get("type") == "control_request":
                req = m.get("request") or {}
                if req.get("subtype") != "can_use_tool":
                    continue
                self.claude_asks.setdefault(conv, {})[str(m.get("request_id"))] = req
            forward(m)
            if m.get("type") == "result":
                try:
                    proc.stdin.close()
                except Exception:
                    pass
        code = proc.wait()
        if self.claude.get(conv) is proc:
            self.claude.pop(conv, None)
            self._fail(conv, err.text() or f"claude가 답 없이 꺼졌어요 (종료 코드 {code})")

    def _claude_answer(self, conv: str, r: dict) -> None:
        """The user's answer to one permission question. What runs is exactly what Claude asked and
        the screen showed: the input comes from this Runner's memory, not from the command."""
        rid = str(r.get("request_id"))
        req = self.claude_asks.get(conv, {}).pop(rid, None)
        if req is None:
            raise ProviderError("이미 끝난 승인 요청이에요")
        if r["behavior"] == "deny":
            out: dict[str, Any] = {"behavior": "deny", "message": "The user declined this action."}
        else:
            out = {"behavior": "allow", "updatedInput": req.get("input") or {}}
            if r["behavior"] == "allow_session":
                out["updatedPermissions"] = claude_session_rules(req.get("permission_suggestions"))
        self._claude_write(conv, [{"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": out}}])

    # ------------------------------------------------------------ Antigravity ACP
    def _agy_acp(self, conv: str, cmd: dict) -> None:
        p = cmd["payload"]
        proc = self.acp.get(conv)
        if proc is not None and not proc.alive():
            proc = None
        if "notify" in p:
            if proc:
                proc.notify(p["notify"]["method"], p["notify"]["params"])
            return
        if "respond" in p:
            if proc is None:
                raise ProviderError("이미 끝난 승인 요청이에요")
            proc.write({"jsonrpc": "2.0", **p["respond"]})
            return
        if proc is None:
            proc = _JsonRpcProc(self.argv["agy"], None, self._forward(conv), self._exited(conv, self.acp), AGY_ANSWERS)
            self.acp[conv] = proc
        sid = None
        for s in self._fill_files(p["steps"]):
            method = s["method"]
            if method == "initialize" and proc.ready:
                continue
            params = json.loads(json.dumps(s["params"]).replace("{SESSION_ID}", sid or "{SESSION_ID}"))
            if method == "session/load" and proc.session == params.get("sessionId"):
                continue  # already open here; loading again would replay the whole conversation
            if method == "session/prompt":
                threading.Thread(target=self._agy_prompt, args=(conv, proc, params), daemon=True).start()
                continue
            proc.muted = method == "session/load"
            try:
                res = proc.request(method, params)
            finally:
                proc.muted = False
            if method == "initialize":
                proc.ready = True
            sid = (res.get("result") or {}).get("sessionId") or sid
            if method in ("session/new", "session/load"):
                proc.session = sid or params.get("sessionId")

    def _agy_prompt(self, conv: str, proc: _JsonRpcProc, params: dict) -> None:
        run = self.run_of.get(conv)
        try:
            proc.request("session/prompt", params, 6 * 3600)
        except ProviderError as e:
            if self.run_of.get(conv) == run:
                self._fail(conv, str(e))

    # ------------------------------------------------------------ local: import existing conversations
    def _local_codex_read(self, cmd: dict) -> dict:
        step = cmd["payload"]["steps"][0]
        proc = _JsonRpcProc(self.argv["codex"], None, lambda m: None)
        try:
            proc.request("initialize", {"clientInfo": {"name": "nyang_studio", "title": "냥's 작업실", "version": "0.2.0"}})
            proc.notify("initialized")
            return proc.request(step["method"], step["params"], timeout=60)
        finally:
            proc.stop()

    def _transcript_files(self) -> list[Path]:
        root = (self.claude_home / "projects").resolve()
        out = []
        for f in root.glob("*/*.jsonl"):
            if f.is_symlink() or f.parent.is_symlink() or not CLAUDE_SESSION_ID.match(f.stem):
                continue
            if root not in f.resolve().parents:
                continue
            out.append(f)
        return out

    @staticmethod
    def _prune(line: dict) -> Optional[dict]:
        if line.get("type") not in ("user", "assistant") or not isinstance(line.get("message"), dict):
            return None
        content = line["message"].get("content")
        if isinstance(content, list):
            keep = []
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text":
                    keep.append({"type": "text", "text": str(b.get("text", ""))[:50000]})
                elif b.get("type") == "tool_use":
                    keep.append({"type": "tool_use", "name": str(b.get("name", ""))[:80]})
                elif b.get("type") == "image":
                    keep.append({"type": "image"})
            content = keep
        elif isinstance(content, str):
            content = content[:50000]
        else:
            return None
        return {"type": line["type"], "timestamp": line.get("timestamp"), "isSidechain": line.get("isSidechain"),
                "isMeta": line.get("isMeta"), "message": {"content": content}}

    def _local_claude_transcripts(self, cmd: dict) -> dict:
        p = cmd["payload"]
        files = self._transcript_files()
        if p["op"] == "list":
            rows = []
            for f in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)[:100]:
                preview = ""
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for i, raw in enumerate(fh):
                        if i > 200:
                            break
                        try:
                            ln = self._prune(json.loads(raw))
                        except json.JSONDecodeError:
                            continue
                        c = ln and ln["message"]["content"]
                        if ln and ln["type"] == "user" and not ln.get("isMeta"):
                            preview = c if isinstance(c, str) else next((b["text"] for b in c if b["type"] == "text"), "")
                            if preview:
                                break
                st = f.stat()
                rows.append({"session_id": f.stem, "folder": f.parent.name, "size": st.st_size,
                             "mtime": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                             "preview": preview[:120]})
            return {"rows": rows}
        match = [f for f in files if f.stem == p["session_id"]]
        if not match:
            raise FileNotFoundError("그 세션 기록 파일이 없어요")
        f = match[0]
        if f.stat().st_size > 50 * 1024 * 1024:
            raise ValueError("기록 파일이 50MB보다 커요")
        lines = []
        with open(f, encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                try:
                    ln = self._prune(json.loads(raw))
                except json.JSONDecodeError:
                    continue
                if ln:
                    lines.append(ln)
        return {"lines": lines[-4000:]}

    def _local_agy_cli(self, cmd: dict) -> dict:
        r = subprocess.run(self.argv["agy_cli"] + cmd["payload"]["argv"][1:], capture_output=True, text=True, timeout=30,
                           env=child_env())
        if r.returncode != 0:
            raise RuntimeError(f"agy exit {r.returncode}")
        return {"stdout": r.stdout[:20000]}

    # ------------------------------------------------------------ local: git worktrees
    def _git(self, *args: str, timeout: int = 60) -> str:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        r = subprocess.run(self.argv["git"] + list(args), capture_output=True, text=True, timeout=timeout, env=env)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip()[:300])
        return r.stdout

    def _inside_base(self, path: str) -> Path:
        base = self.worktree_base.resolve()
        real = Path(path).resolve()
        if base not in real.parents:
            raise Refused("worktree path is outside the Studio worktree folder")
        return real

    def _local_git(self, cmd: dict) -> dict:
        p = cmd["payload"]
        op = p["op"]
        if op == "worktree_add":
            top = self._git("-C", p["repo"], "rev-parse", "--show-toplevel").strip()
            sha = self._git("-C", top, "rev-parse", "--verify", "HEAD^{commit}").strip()
            self.worktree_base.mkdir(parents=True, exist_ok=True)
            os.chmod(self.worktree_base, 0o700)
            dest = self.worktree_base / p["name"]
            if dest.exists():
                raise FileExistsError("같은 이름의 작업 공간이 이미 있어요")
            self._git("-C", top, "worktree", "add", "-b", p["branch"], str(dest), sha)
            return {"op": op, "path": str(dest.resolve()), "base_sha": sha, "branch": p["branch"]}
        path = self._inside_base(p["path"])
        if op == "worktree_diff":
            diff = self._git("-C", str(path), "diff", p["base_sha"])
            new = self._git("-C", str(path), "ls-files", "--others", "--exclude-standard").split()
            if new:
                diff += "\n# 새 파일 (아직 git에 추가 안 됨)\n" + "\n".join(new)
            return {"op": op, "diff": diff[:200000]}
        if op == "worktree_remove":
            self._git("-C", p["repo"], "worktree", "remove", str(path))  # no --force: refuses if there are changes
            return {"op": op}
        raise Refused(f"unknown git op {op}")
