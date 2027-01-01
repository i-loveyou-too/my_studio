"""Write DEMO-only example responses for the front end (every object has origin=fixture)."""
import os
os.environ.setdefault("NYANG_ALLOWED_HOSTS", "testserver")  # TestClient host; real runs allow loopback only
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from fastapi.testclient import TestClient  # noqa: E402

from nyang_studio.api.app import create_app  # noqa: E402
from nyang_studio.demo import seed_demo  # noqa: E402
from nyang_studio.store import Store  # noqa: E402

st = Store()
from nyang_studio.domain.models import utcnow  # noqa: E402
seed_demo(st, observed_at=utcnow())  # fresh timestamps so the example shows ONLINE/verified states
c = TestClient(create_app(st))
out = ROOT / "packages" / "contracts" / "examples"
for name, path in (("demo_snapshot", "/api/v1/workspace/snapshot?workspace=demo"),
                   ("demo_providers", "/api/v1/providers?workspace=demo"),
                   ("demo_quotas", "/api/v1/quotas/current?workspace=demo"),
                   ("live_snapshot_empty", "/api/v1/workspace/snapshot?workspace=live")):
    body = c.get(path).json()
    body = {"_note": "DEMO/fixture example — not real account data", "response": body}
    (out / f"{name}.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
# Codex only, pinned to the user's Mac shape (치이카와 with 5 real-shape threads + real quota numbers)
from nyang_studio.demo import seed_codex_real_shape  # noqa: E402

st2 = Store()
seed_codex_real_shape(st2, observed_at=utcnow())
c2 = TestClient(create_app(st2))
body = {"_note": "DEMO/fixture — shape and quota numbers from the user's Mac (codex-cli 0.174.0-alpha.17, "
                 "2026-12-29 05:59Z); thread ids pseudonymized, accountId removed. Not live.",
        "response": c2.get("/api/v1/workspace/snapshot?workspace=demo").json()}
(out / "codex_real_shape_snapshot.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
print("ok")
