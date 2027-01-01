#!/usr/bin/env python3
"""냥's 작업실 read-only probe for the user's Mac.  (stdlib only, Python 3.9+)

What it does
- Runs version/help/status commands for codex, claude and agy if they are installed.
- Asks codex app-server for its JSON schema, account rate limits and a short thread list.
- Runs `agy usage --json`.
- Writes everything, sanitized, into ./evidence/<timestamp>/ next to this file.

What it never does
- Installs, updates, logs in or out, or changes any setting or file outside ./evidence.
- Starts a model turn (no prompts are sent).
- Reads credential files, cookies, keychains or transcripts.
- Keeps emails, account names, prompts, thread titles/previews or full paths.

Run:  python3 -I runner/probe/mac_probe.py        (takes ~1 minute)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = HERE / "evidence" / STAMP
TIMEOUT = 25

SENSITIVE_KEY = re.compile(r"(email|e-mail|account(name|_name|id|_id)?|user(name|id|_id)?|org(anization)?(id|_id)?|"
                           r"token|secret|key|cookie|password|preview|title|name|prompt|text|message|path|cwd|dir|"
                           r"home|useragent|user_agent|session(id|_id)?|project(id|_id)?|gitinfo|uuid|pid)$", re.I)
# Inside these lists a "name" is a model group or limit name, not a person (agy usage).
NAME_OK_UNDER = {"groups", "buckets"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
KEEP_EVEN_IF_MATCH = {"model_group", "modelGroup", "limitName", "limit_name", "limitId", "hook_event_name",
                      "authMethod", "type", "kind", "status", "source", "model", "bucket", "window", "period"}


def sanitize(obj, depth=0, parent=None):
    """Keep structure and numbers; drop values of sensitive-looking keys; scrub emails and home paths."""
    if depth > 12:
        return "<depth>"
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            name_ok = k == "name" and parent in NAME_OK_UNDER and isinstance(v, str)
            if SENSITIVE_KEY.search(str(k)) and k not in KEEP_EVEN_IF_MATCH and not name_ok:
                out[k] = f"<redacted:{type(v).__name__}>"
            else:
                out[k] = sanitize(v, depth + 1, parent=k)
        return out
    if isinstance(obj, list):
        return [sanitize(v, depth + 1, parent=parent) for v in obj[:50]]
    if isinstance(obj, str):
        s = EMAIL.sub("<email>", obj)
        s = s.replace(str(Path.home()), "~")
        return s[:500]
    return obj


def scrub_text(s: str) -> str:
    return EMAIL.sub("<email>", s.replace(str(Path.home()), "~"))[:20000]


def run(argv: list[str], name: str) -> dict:
    shown = [scrub_text(a) for a in argv]  # e.g. the --out path holds the Mac user name
    if shutil.which(argv[0]) is None:
        rec = {"argv": shown, "installed": False}
    else:
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            rec = {"argv": shown, "installed": True, "exit_code": p.returncode,
                   "stdout": scrub_text(p.stdout), "stderr": scrub_text(p.stderr)}
        except subprocess.TimeoutExpired:
            rec = {"argv": shown, "installed": True, "error": "timeout"}
    (OUT / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    return rec


def json_cmd(argv: list[str], name: str) -> dict:
    rec = run(argv, name)
    if rec.get("stdout"):
        try:
            rec["parsed_sanitized"] = sanitize(json.loads(rec["stdout"]))
            rec["stdout"] = "<parsed, see parsed_sanitized>"
        except json.JSONDecodeError:
            rec["parse_error"] = True
        (OUT / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    return rec


class JsonRpcStdio:
    """Minimal newline-delimited JSON-RPC client for `codex app-server` (stdio transport)."""

    def __init__(self, argv):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, bufsize=1)
        self.msgs: list[dict] = []
        self.lock = threading.Lock()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        for line in self.p.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                m = json.loads(line)
            except json.JSONDecodeError:
                m = {"_unparsed": line[:200]}
            with self.lock:
                self.msgs.append(m)

    def send(self, msg: dict):
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def wait_id(self, mid, timeout=TIMEOUT):
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                for m in self.msgs:
                    if m.get("id") == mid and ("result" in m or "error" in m):
                        return m
            time.sleep(0.05)
        return {"id": mid, "error": "timeout"}

    def close(self):
        try:
            self.p.stdin.close()
            self.p.terminate()
            self.p.wait(5)
        except Exception:
            self.p.kill()


def codex_rpc():
    if shutil.which("codex") is None:
        return {"installed": False}
    c = JsonRpcStdio(["codex", "app-server"])
    out = {}
    try:
        c.send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"clientInfo": {"name": "nyang_studio_probe", "title": "nyang probe", "version": "0.0.1"}}})
        out["initialize"] = sanitize(c.wait_id(1))
        c.send({"jsonrpc": "2.0", "method": "initialized"})
        c.send({"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read"})
        out["account/rateLimits/read"] = sanitize(c.wait_id(2))
        c.send({"jsonrpc": "2.0", "id": 3, "method": "thread/list", "params": {"limit": 5}})
        tl = c.wait_id(3)
        # keep only shape + a few safe fields per thread
        data = ((tl.get("result") or {}).get("data")) or []
        out["thread/list"] = {
            "count": len(data),
            "keys_seen": sorted({k for t in data if isinstance(t, dict) for k in t}),
            "threads": [{k: t.get(k) for k in ("id", "status", "source", "model", "createdAt", "updatedAt")}
                        for t in data if isinstance(t, dict)],
            "error": tl.get("error"),
        }
        with c.lock:
            out["notifications_seen"] = sorted({m.get("method") for m in c.msgs if m.get("method")})
    finally:
        c.close()
        err = c.p.stderr.read() if c.p.stderr else ""
        out["stderr_tail"] = scrub_text(err)[-2000:]
    (OUT / "codex_rpc.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"observed_at": datetime.now(timezone.utc).isoformat(), "platform": sys.platform,
                "python": sys.version.split()[0], "steps": []}

    def step(name, fn, *a):
        t = time.time()
        try:
            r = fn(*a)
            ok = not (isinstance(r, dict) and r.get("error"))
        except Exception as e:  # keep going; record the failure
            r, ok = {"exception": repr(e)[:300]}, False
            (OUT / f"{name}.json").write_text(json.dumps(r), encoding="utf-8")
        manifest["steps"].append({"name": name, "ok": ok, "seconds": round(time.time() - t, 1)})
        print(("✓ " if ok else "· ") + name)

    # Codex
    step("codex_version", run, ["codex", "--version"], "codex_version")
    step("codex_app_server_help", run, ["codex", "app-server", "--help"], "codex_app_server_help")
    if shutil.which("codex"):
        step("codex_schema", run, ["codex", "app-server", "generate-json-schema", "--out", str(OUT / "codex-schema")],
             "codex_schema")
    step("codex_rpc", codex_rpc)
    # Claude Code
    step("claude_version", run, ["claude", "--version"], "claude_version")
    step("claude_auth_status", json_cmd, ["claude", "auth", "status"], "claude_auth_status")
    step("claude_agents", json_cmd, ["claude", "agents", "--json"], "claude_agents")
    step("claude_help", run, ["claude", "--help"], "claude_help")
    # Antigravity
    step("agy_version", run, ["agy", "--version"], "agy_version")
    step("agy_login_status", run, ["agy", "login", "--status"], "agy_login_status")
    step("agy_usage", json_cmd, ["agy", "usage", "--json"], "agy_usage")
    step("agy_acp_help", run, ["agy", "acp", "--help"], "agy_acp_help")
    step("agy_help", run, ["agy", "--help"], "agy_help")

    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장 위치: {OUT}\n열어 보고 남기고 싶지 않은 내용이 있으면 지운 뒤에 Claude Code 세션에 넘겨 주세요.")


if __name__ == "__main__":
    main()
