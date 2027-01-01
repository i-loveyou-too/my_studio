"""Build the one ZIP: backend + the latest Studio screen (apps/web) + deploy files.

  python -I scripts/build_bundle.py [--ui /mnt/project-files/nyang-studio-prototype] [--out ..]

- The screen is copied from the design folder as it is (never edited); design check
  screenshots are left out.
- Personal-data scan: refuses to build if a file holds a home path other than the demo
  placeholders, an account/org id with a real-looking value, a key-like secret, or an
  email address outside example/invalid domains.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))
from nyang_studio import __version__  # noqa: E402

UI_REQUIRED = ("index.html", "app.js", "art.js", "chat.js", "style.css")
UI_SKIP = lambda name: name.startswith("check-") and name.endswith(".png")  # design check screenshots  # noqa: E731
UI_SKIP_EXT = {".py"}  # helper scripts the design thread used to make preset sheets
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", ".task-notes", "secrets", "backups", "node_modules", ".git"}
SKIP_FILES = {".env"}
OK_HOMES = {"/Users/demo", "/Users/me", "/Users/someone", "/Users/x"}
LEAKS = [
    (re.compile(r"/Users/[A-Za-z0-9._-]+"), lambda m: m.group(0) not in OK_HOMES, "home folder path"),
    (re.compile(r'"(accountId|orgId|storedLoginOrganizationUuid|sessionId)"\s*:\s*"([^"]+)"'),
     lambda m: bool(re.fullmatch(r"[0-9a-fA-F-]{20,}", m.group(2))) and not re.search(r"0000|demo", m.group(2)),
     "account id"),
    (re.compile(r"\b(cwa|nyl|sk-ant|sk)_[A-Za-z0-9_-]{24,}"),
     lambda m: not re.search(r"test|fake|example|demo", m.group(0)), "secret-looking key"),
    (re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}"),
     lambda m: not re.search(r"@(example\.(com|org|net|invalid)|.*\.invalid|anthropic\.com)$", m.group(0)), "email address"),
]


def scan(base: Path) -> list[str]:
    bad = []
    for f in base.rglob("*"):
        if not f.is_file() or f.suffix in (".png", ".zip", ".dump", ".db"):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for rx, real, what in LEAKS:
            for m in rx.finditer(text):
                if real(m):
                    bad.append(f"{f.relative_to(base)}: {what}: {m.group(0)[:60]}")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ui", default=str(ROOT.parent / "nyang-studio-prototype"))
    ap.add_argument("--out", default=str(ROOT.parent))
    a = ap.parse_args()
    name = f"nyang-studio-v{__version__}"
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / name
        shutil.copytree(ROOT, stage, ignore=lambda d, fs: [x for x in fs if x in SKIP_DIRS or x in SKIP_FILES
                                                         or x.endswith(".pyc")])
        web = stage / "apps" / "web"
        web.mkdir(parents=True, exist_ok=True)
        ui = Path(a.ui)
        manifest = {}
        for fn in UI_REQUIRED:
            if not (ui / fn).is_file():
                raise SystemExit(f"화면 파일이 없어요: {ui / fn}")
        for src in sorted(ui.rglob("*")):
            rel = src.relative_to(ui)
            if not src.is_file() or UI_SKIP(src.name) or src.suffix in UI_SKIP_EXT or any(p in SKIP_DIRS for p in rel.parts):
                continue
            dst = web / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            manifest[rel.as_posix()] = hashlib.sha256(src.read_bytes()).hexdigest()[:16]
        (web / "UI_VERSION.json").write_text(json.dumps({"copied_from": "design prototype", "files": manifest},
                                                        ensure_ascii=False, indent=2))
        bad = scan(stage)
        if bad:
            raise SystemExit("개인 정보처럼 보이는 내용이 있어서 멈췄어요:\n" + "\n".join(bad[:30]))
        out = Path(a.out) / f"{name}.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                if f.is_file():
                    zi = zipfile.ZipInfo.from_file(f, f.relative_to(stage.parent).as_posix())
                    zi.external_attr = (0o755 if f.suffix in (".sh", ".command") else 0o644) << 16
                    z.writestr(zi, f.read_bytes(), zipfile.ZIP_DEFLATED)
        print(out, os.path.getsize(out), "UI files:", len(manifest), ", ".join(sorted(manifest)))


if __name__ == "__main__":
    main()
