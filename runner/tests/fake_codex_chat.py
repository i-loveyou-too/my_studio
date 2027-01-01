"""Fake codex app-server for executor tests: thread/start, turn/start (streams), turn/interrupt."""
import json, sys
def out(m): print(json.dumps(m), flush=True)
for line in sys.stdin:
    m = json.loads(line); mid, meth = m.get("id"), m.get("method")
    if meth == "initialize": out({"jsonrpc": "2.0", "id": mid, "result": {}})
    elif meth == "thread/start": out({"jsonrpc": "2.0", "id": mid, "result": {"thread": {"id": "thr_exec_1"}}})
    elif meth == "turn/start":
        assert m["params"]["threadId"] == "thr_exec_1", m
        out({"jsonrpc": "2.0", "id": mid, "result": {"turn": {"id": "t1"}}})
        out({"jsonrpc": "2.0", "method": "turn/started", "params": {"threadId": "thr_exec_1", "turn": {"id": "t1"}}})
        out({"jsonrpc": "2.0", "method": "item/agentMessage/delta", "params": {"threadId": "thr_exec_1", "itemId": "a", "delta": "안녕"}})
        out({"jsonrpc": "2.0", "method": "turn/completed", "params": {"threadId": "thr_exec_1", "turn": {"id": "t1", "status": "completed"}}})
