import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "mac_probe", Path(__file__).resolve().parents[3] / "runner" / "probe" / "mac_probe.py")
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)


def test_sanitize_drops_identity_and_keeps_numbers():
    raw = {"authMethod": "claude.ai", "email": "me@example.com", "orgName": "x", "loggedIn": True,
           "quotas": [{"model_group": "Gemini", "remaining_percent": 99, "note": "contact me@example.com"}],
           "threads": [{"id": "t1", "preview": "secret prompt", "cwd": "/Users/me/x"}]}
    s = mp.sanitize(raw)
    assert s["authMethod"] == "claude.ai" and s["loggedIn"] is True
    assert s["email"].startswith("<redacted") and s["orgName"].startswith("<redacted")
    assert s["quotas"][0]["model_group"] == "Gemini" and s["quotas"][0]["remaining_percent"] == 99
    assert "<email>" in s["quotas"][0]["note"]
    assert s["threads"][0]["preview"].startswith("<redacted") and s["threads"][0]["cwd"].startswith("<redacted")


def test_probe_never_sends_prompts():
    src = (Path(mp.__file__)).read_text()
    for bad in ("turn/start", "thread/start", '"-p"', "login\", \"--no-browser", "install", "update"):
        if bad in ("install", "update"):
            # only allowed inside comments/docstrings
            code = [l for l in src.splitlines() if bad in l and not l.strip().startswith(("#", "-", "What", "Run"))]
            assert not any("[\"" in l and bad in l for l in code), bad
        else:
            assert bad not in src, bad


def test_sanitize_drops_account_id_user_agent_and_home_path():
    raw = {"result": {"accountId": "acct-0000-demo", "userAgent": "probe (Mac OS 26; arm64)", "codexHome": "/x",
                      "rateLimits": {"limitId": "codex", "planType": "plus", "primary": {"usedPercent": 38}}}}
    s = mp.sanitize(raw)["result"]
    assert s["accountId"].startswith("<redacted") and s["userAgent"].startswith("<redacted")
    assert s["codexHome"].startswith("<redacted")
    assert s["rateLimits"]["limitId"] == "codex" and s["rateLimits"]["primary"]["usedPercent"] == 38
    import pathlib
    assert mp.scrub_text(str(pathlib.Path.home()) + "/Documents/x") == "~/Documents/x"


def test_sanitize_keeps_agy_group_names_but_not_claude_identity():
    agy = {"command": {"name": "usage", "data": {"groups": [{"name": "Gemini Models", "buckets": [
        {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "remaining_fraction": 1}]}]}}}
    s = mp.sanitize(agy)
    g = s["command"]["data"]["groups"][0]
    assert g["name"] == "Gemini Models" and g["buckets"][0]["name"] == "Five Hour Limit Remaining"
    assert s["command"]["name"].startswith("<redacted")  # a name outside groups/buckets is still dropped
    cl = mp.sanitize({"orgId": "org-demo", "storedLoginOrganizationUuid": "org-demo", "authMethod": "claude.ai"})
    assert cl["orgId"].startswith("<redacted") and cl["storedLoginOrganizationUuid"].startswith("<redacted")
    rows = mp.sanitize([{"pid": 1, "sessionId": "sess-demo", "status": "idle", "kind": "interactive"}])
    assert rows[0]["sessionId"].startswith("<redacted") and rows[0]["pid"].startswith("<redacted")
    assert rows[0]["status"] == "idle"
