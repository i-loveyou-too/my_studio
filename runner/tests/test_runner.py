import json
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nyang_runner.codex_bridge import CodexBridge  # noqa: E402
from nyang_runner.hook_server import make_server, serve_in_thread, strip_content  # noqa: E402
from nyang_runner.spool import Spool  # noqa: E402


def test_spool_persists_and_resends_in_order(tmp_path):
    s = Spool(tmp_path / "s.jsonl", "mac/codex")
    s.put("codex", {"a": 1}); s.put("codex", {"a": 2}); s.put("codex", {"a": 3})
    calls = []
    assert s.flush(lambda r: calls.append(r["runner_seq"]) or r["runner_seq"] < 2) == 1
    s2 = Spool(tmp_path / "s.jsonl", "mac/codex")  # restart
    assert [r["runner_seq"] for r in s2.pending()] == [2, 3]
    assert s2.put("codex", {"a": 4})["runner_seq"] == 4
    assert (tmp_path / "s.jsonl").stat().st_mode & 0o077 == 0


def test_hook_server_requires_token_and_strips_content():
    got = []
    srv = make_server(0, "tok-123", got.append)
    serve_in_thread(srv)
    url = f"http://127.0.0.1:{srv.server_address[1]}/hook"
    body = json.dumps({"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash",
                       "tool_input": {"command": "rm -rf ~/secret && npm test"}, "prompt": "p"}).encode()
    bad = urllib.request.Request(url, data=body, headers={"X-Nyang-Token": "nope", "Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(bad, timeout=5)
    assert e.value.code == 401
    ok = urllib.request.Request(url, data=body, headers={"X-Nyang-Token": "tok-123", "Content-Type": "application/json"})
    with urllib.request.urlopen(ok, timeout=5) as r:
        assert r.status == 200 and r.read() == b"{}"
    srv.shutdown()
    assert got[0]["tool_input"] == {"command": "pytest"} and "prompt" not in got[0]
    assert strip_content({"hook_event_name": "Stop", "last_assistant_message": "x"}) == {"hook_event_name": "Stop"}


def test_codex_bridge_observe_only_against_fake_server():
    out = []
    b = CodexBridge(out.append, argv=[sys.executable, "-I", str(ROOT / "tests" / "fake_app_server.py")],
                    quota_interval_s=3600)
    b.start()
    end = time.time() + 5
    while time.time() < end and len(out) < 3:
        time.sleep(0.05)
    b.stop()
    kinds = [("method" in m and m["method"]) or ("rateLimits" in m.get("result", {}) and "rl") or "list" for m in out]
    assert "turn/started" in kinds and "rl" in kinds and "list" in kinds
    with pytest.raises(PermissionError):
        b._send("turn/start", {})


def test_end_to_end_runner_to_api(tmp_path):
    """Fake app-server -> bridge -> spool -> API ingest -> snapshot shows the session and quota."""
    sys.path.insert(0, str(ROOT.parent / "services" / "api"))
    from fastapi.testclient import TestClient
    from nyang_studio.api.app import create_app
    from nyang_studio.store import Store

    api = TestClient(create_app(Store(), runner_token="rt-0123456789"))
    sp = Spool(tmp_path / "c.jsonl", "mac/codex")
    b = CodexBridge(lambda m: sp.put("codex", m),
                    argv=[sys.executable, "-I", str(ROOT / "tests" / "fake_app_server.py")], quota_interval_s=3600)
    b.start()
    end = time.time() + 5
    while time.time() < end and len(sp.pending()) < 3:
        time.sleep(0.05)
    b.stop()

    def send(rec):
        return api.post("/api/v1/runner/ingest", json=rec, headers={"X-Runner-Token": "rt-0123456789"}).status_code == 200

    sp.flush(send)
    assert sp.pending() == []
    snap = api.get("/api/v1/workspace/snapshot").json()
    refs = {s["provider_session_ref"]: s["state"] for s in snap["sessions"]}
    assert refs.get("thr_x") == "ACTIVE"
    codex_q = next(q for q in snap["quotas"] if q["provider"] == "codex")
    assert codex_q["status"] == "ok" and codex_q["windows"][0]["remaining_pct"] == 90


def test_claude_agents_poller_strips_identity():
    from nyang_runner.claude_agents_poller import read_agents
    rows = read_agents([sys.executable, "-I", str(ROOT / "tests" / "fake_claude.py"), "agents", "--json"])
    assert rows == [{"sessionId": "sess-x", "kind": "interactive", "startedAt": 1798524501048,
                     "status": "idle", "pid": 0}]
