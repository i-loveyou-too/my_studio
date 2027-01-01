"""Load sanitized fixtures into the DEMO workspace only (spec §0.7)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .domain.models import DataOrigin, ProviderKind
from .store import Store

FIXTURE_DIR = Path(__file__).resolve().parents[3] / "fixtures"
DEMO_NOW = datetime(2026, 12, 29, 4, 12, tzinfo=timezone.utc)


def load_fixture(rel: str) -> dict:
    data = json.loads((FIXTURE_DIR / rel).read_text(encoding="utf-8"))
    assert data["_fixture"]["DEMO_FIXTURE"] is True, rel
    return data


def seed_demo(store: Store, observed_at: datetime = DEMO_NOW) -> dict[str, dict]:
    out = {}
    for path in sorted(p for p in FIXTURE_DIR.rglob("*.json") if "chat" not in p.relative_to(FIXTURE_DIR).parts):
        rel = str(path.relative_to(FIXTURE_DIR))
        data = load_fixture(rel)
        prov = ProviderKind(data["provider"])
        if rel.endswith("_bad.json") or data["_fixture"].get("superseded_by"):
            continue  # edge cases and pre-pin guesses are for tests, not the demo screen
        out[rel] = store.ingest("demo", prov, data["raw"], origin=DataOrigin.FIXTURE, observed_at=observed_at)
    return out


def seed_codex_real_shape(store: Store, observed_at: datetime = DEMO_NOW, include_schema_sequence: bool = False) -> None:
    """Codex fixtures captured on the user's Mac (codex-cli 0.174.0-alpha.17): thread list + rate limits.
    The schema-built live sequence was NOT observed, so it is only added when asked. DEMO workspace only."""
    rels = ["codex/thread_list_v0174_real.json", "codex/rate_limits_v0174_real.json"]
    if include_schema_sequence:
        rels.append("codex/live_sequence_v0174_schema.json")
    for rel in rels:
        store.ingest("demo", ProviderKind.CODEX, load_fixture(rel)["raw"], origin=DataOrigin.FIXTURE,
                     observed_at=observed_at)
