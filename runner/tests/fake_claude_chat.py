"""Fake `claude -p --input-format stream-json ...` for executor tests."""
import json, sys
assert "-p" in sys.argv and "--dangerously-skip-permissions" not in sys.argv
for line in sys.stdin:
    m = json.loads(line)
    content = m["message"]["content"]
    has_img = any(c.get("type") == "image" and len(c["source"]["data"]) > 0 and "{" not in c["source"]["data"] for c in content)
    print(json.dumps({"type": "system", "subtype": "init", "session_id": "cc_exec"}), flush=True)
    print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "image ok" if has_img else "text ok"}]}}), flush=True)
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False}), flush=True)
