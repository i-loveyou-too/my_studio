"""Write OpenAPI + JSON Schemas to packages/contracts (front end can generate TS types from these).

Run: python -I scripts/export_contracts.py   (from repo root, with services/api on PYTHONPATH)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from nyang_studio.api.app import create_app  # noqa: E402
from nyang_studio.domain import models as m  # noqa: E402

out = ROOT / "packages" / "contracts"
(out / "schema").mkdir(parents=True, exist_ok=True)
(out / "openapi.json").write_text(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2), encoding="utf-8")
for name in ("StudioEvent", "Session", "QuotaWindow", "ContextSample", "ProviderDescriptor", "Employee",
             "Approval", "ManualBrief", "ImportedArtifact", "ErrorEnvelope"):
    schema = getattr(m, name).model_json_schema()
    (out / "schema" / f"{name}.schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
from nyang_studio.chat import models as cm  # noqa: E402

for name in ("Project", "Conversation", "ChatMessage", "Attachment", "Run", "Meeting", "Handoff", "UserAction",
             "Notification", "ImportRequest", "Worktree"):
    schema = getattr(cm, name).model_json_schema()
    (out / "schema" / f"chat.{name}.schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", out)
