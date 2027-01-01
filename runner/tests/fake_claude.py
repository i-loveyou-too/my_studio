"""Fake `claude agents --json` for tests."""
import json
import sys

assert sys.argv[-2:] == ["agents", "--json"]
print(json.dumps([{"pid": 4242, "cwd": "/Users/someone/secret-project", "kind": "interactive",
                   "startedAt": 1798524501048, "sessionId": "sess-x", "name": "my private title", "status": "idle"}]))
