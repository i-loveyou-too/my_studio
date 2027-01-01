"""DEMO chat transcripts for the front end (fixtures only; no model is called)."""
import os
os.environ.setdefault("NYANG_ALLOWED_HOSTS", "testserver")  # TestClient host; real runs allow loopback only
import json
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from fastapi.testclient import TestClient  # noqa: E402

from nyang_studio.api.app import create_app  # noqa: E402
from nyang_studio.store import Store  # noqa: E402

tmp = Path(tempfile.mkdtemp())
work = tmp / "projects" / "aimon"
work.mkdir(parents=True)
st = Store()
c = TestClient(create_app(st, data_dir=str(tmp / "data")))
emp = {e.display_name: str(e.id) for e in st.ws("demo").employees.values()}
H = lambda: {"X-Nyang-User-Action": "ui-" + uuid.uuid4().hex[:12]}  # noqa: E731
pid = c.post("/api/v1/projects?workspace=demo", json={"name": "AIMON", "roots": [str(work.parent)]}).json()["id"]
out = {"_note": "DEMO/fixture transcripts — no model was called. Paths are temp demo paths.", "project_id": pid, "chats": {}}
for who, text in (("치이카와", "출석 버튼이 두 번 눌려요. 고쳐 줘"), ("하치와레", "설계 검토해 줘"), ("우사기", "공모전 찾아 줘")):
    cid = c.post("/api/v1/conversations?workspace=demo", json={"project_id": pid, "employee_id": emp[who],
                                                                "work_folder": str(work)}).json()["id"]
    c.post(f"/api/v1/conversations/{cid}/messages?workspace=demo", json={"text": text}, headers=H())
    out["chats"][who] = {"conversation": next(x for x in c.get("/api/v1/conversations?workspace=demo").json() if x["id"] == cid),
                         "messages_before_approval": c.get(f"/api/v1/conversations/{cid}/messages?workspace=demo").json()}
    if who == "치이카와":
        key = out["chats"][who]["messages_before_approval"][-1]["data"]["approval_key"]
        c.post(f"/api/v1/conversations/{cid}/approvals?workspace=demo", json={"approval_key": key, "decision": "approve"}, headers=H())
        out["chats"][who]["messages_after_approval"] = c.get(f"/api/v1/conversations/{cid}/messages?workspace=demo").json()
out["model_options"] = {p: c.get(f"/api/v1/providers/{p}/model-options?workspace=demo").json()
                        for p in ("codex", "claude_code", "antigravity", "muse")}
dest = ROOT / "packages" / "contracts" / "examples" / "chat_demo_transcripts.json"
dest.write_text(json.dumps(out, ensure_ascii=False, indent=2).replace(str(tmp), "/demo"), encoding="utf-8")
print("ok", dest)
