"""Fake `codex app-server` for tests: answers initialize, thread/list, thread/read, account/rateLimits/read and emits one notification."""
import time
import json
import sys

for line in sys.stdin:
    m = json.loads(line)
    mid, method = m.get("id"), m.get("method")
    if method == "initialize":
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"userAgent": "fake"}}), flush=True)
    elif method == "thread/list":
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"data": [{"id": "thr_x", "status": {"type": "idle"}}]}}), flush=True)
        print(json.dumps({"jsonrpc": "2.0", "method": "turn/started", "params": {"threadId": "thr_x", "turn": {"id": "t1"}}}), flush=True)
    elif method == "thread/read":
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"thread": {"id": m["params"]["threadId"], "turns": [
            {"id": "t1", "status": "completed", "items": [{"type": "agentMessage", "id": "a", "text": "예전 답"}]}]}}}), flush=True)
    elif method == "account/rateLimits/read":
        print(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"rateLimits": {"limitId": "codex",
              "primary": {"usedPercent": 10, "windowDurationMins": 300, "resetsAt": int(time.time()) + 3 * 3600}}}}), flush=True)
