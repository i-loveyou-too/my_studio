"""Mac auto-start files: valid plists, loopback only, nothing that starts a model turn."""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy" / "macos"
MODEL_STARTERS = ("claude -p", "codex exec", "turn/start", "session/prompt", "agy acp", "--dangerously")


def test_install_renders_valid_plists_with_fake_launchctl(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "launchctl").write_text(f"#!/bin/sh\necho \"$*\" >> {tmp_path}/calls\n")
    (bindir / "launchctl").chmod(0o755)
    env = {**os.environ, "HOME": str(tmp_path), "PATH": f"{bindir}:{os.environ['PATH']}", "PYTHON": sys.executable}
    r = subprocess.run(["bash", str(DEPLOY / "install_launch_agents.sh"), "--chat", "--notify"], env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    agents = tmp_path / "Library" / "LaunchAgents"
    server = plistlib.loads((agents / "com.nyangstudio.server.plist").read_bytes())
    runner = plistlib.loads((agents / "com.nyangstudio.runner.plist").read_bytes())
    assert "127.0.0.1" in server["ProgramArguments"] and not (agents / "com.nyangstudio.agentlink.plist").exists()
    assert runner["ProgramArguments"][-2:] == ["--chat", "--notify"]
    assert "NYANG_RUNNER_TOKEN" not in runner["EnvironmentVariables"]  # token stays in the 0600 file
    tok = tmp_path / ".nyang-studio" / "runner-token"
    assert tok.exists() and tok.stat().st_mode & 0o077 == 0
    assert "bootstrap" in (tmp_path / "calls").read_text()


def test_install_rejects_unknown_flags(tmp_path):
    r = subprocess.run(["bash", str(DEPLOY / "install_launch_agents.sh"), "--dangerously-skip-permissions"],
                       env={**os.environ, "HOME": str(tmp_path), "PYTHON": sys.executable}, capture_output=True, text=True)
    assert r.returncode == 2


def test_deploy_files_start_no_model():
    for f in DEPLOY.iterdir():
        src = f.read_text(encoding="utf-8")
        for bad in MODEL_STARTERS:
            assert bad not in src, (f.name, bad)
