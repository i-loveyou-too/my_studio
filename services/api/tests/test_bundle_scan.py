"""The ZIP build refuses personal data (real home paths, account ids, keys, emails)."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("bb", Path(__file__).resolve().parents[3] / "scripts" / "build_bundle.py")


def test_scan_flags_real_values_and_passes_placeholders(tmp_path):
    bb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bb)
    (tmp_path / "ok.json").write_text('{"accountId": "acct-0000-demo", "path": "/Users/demo/x", "sessionId": "agy_sess_1",'
                                      ' "mail": "t@example.invalid", "key": "cwa_test_secret_value_123456"}')
    assert bb.scan(tmp_path) == []
    # built from pieces so this test file itself passes the scan
    uid, home, key, mail = "7f3c9a1e-2b4d-4e8f" + "-9a0b-1c2d3e4f5a6b", "/Us" + "ers/kyunglim/x", "cw" + "a_Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z", "someone" + "@" + "gmail.com"
    (tmp_path / "bad.json").write_text(f'{{"accountId": "{uid}", "p": "{home}", "k": "{key}", "m": "{mail}"}}')
    kinds = {line.split(": ")[1] for line in bb.scan(tmp_path)}
    assert kinds == {"account id", "home folder path", "secret-looking key", "email address"}
