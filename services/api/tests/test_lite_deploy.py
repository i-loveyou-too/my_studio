"""Docker-free deploy under https://aimon.teamzsoft.com/nyangstudio/ (deploy/lite).

The Studio adds one include block to the existing HTTPS server block and nothing else.
"""
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

LITE = Path(__file__).resolve().parents[3] / "deploy" / "lite"
spec = importlib.util.spec_from_file_location("nginx_attach", LITE / "nginx_attach.py")
na = importlib.util.module_from_spec(spec)
spec.loader.exec_module(na)

HOST = "aimon.teamzsoft.com"
SITE = """# managed partly by Certbot
server {
    server_name aimon.teamzsoft.com;
    location / { proxy_pass http://127.0.0.1:3001; }
    location /nyanghand/ { proxy_pass http://127.0.0.1:8000/; }
    location /omok/ { proxy_pass http://127.0.0.1:3010/; }
    location ~* \\.(png|jpg|css|js)$ { expires 7d; proxy_pass http://127.0.0.1:3001; }
    add_header X-Note "a } brace in a string";
    listen 443 ssl; # managed by Certbot
    ssl_certificate /etc/letsencrypt/live/aimon.teamzsoft.com/fullchain.pem; # managed by Certbot
    ssl_certificate_key /etc/letsencrypt/live/aimon.teamzsoft.com/privkey.pem; # managed by Certbot
}
server {
    if ($host = aimon.teamzsoft.com) { return 301 https://$host$request_uri; }
    listen 80;
    server_name aimon.teamzsoft.com;
    return 404;
}
"""


def test_attach_adds_only_three_lines_inside_the_https_block_and_detach_restores_byte_for_byte():
    assert na.check(SITE, HOST, "/nyangstudio") == []
    out = na.attach(SITE, HOST, "/etc/nginx/snippets/nyang-studio.conf")
    added = [l for l in out.splitlines() if l not in SITE.splitlines()]
    assert len(added) == 3 and "include /etc/nginx/snippets/nyang-studio.conf;" in added[1]
    https_end = out.index("ssl_certificate_key")
    assert https_end < out.index("nyang-studio BEGIN") < out.index("listen 80")   # inside the 443 block, before its }
    assert na.detach(out) == SITE
    assert na.check(out, HOST, "/nyangstudio")  # attaching twice is refused


def test_check_refuses_overlaps_and_ambiguity():
    clash = SITE.replace("location /omok/", "location /nyangstudio/old/")
    assert any("겹쳐요" in p for p in na.check(clash, HOST, "/nyangstudio"))
    twice = SITE + SITE.split("server {", 2)[0] + "server {\n listen 443 ssl; server_name aimon.teamzsoft.com;\n}\n"
    assert any("2개" in p for p in na.check(twice, HOST, "/nyangstudio"))
    assert any("0개" in p for p in na.check(SITE, "other.example.com", "/nyangstudio"))


def test_snippet_stays_under_the_base_path_and_keeps_guards():
    s = na.render((LITE / "nginx-locations.conf.template").read_text(), "/nyangstudio", "/var/www/nyang-studio", "8787", "8787")
    code = re.sub(r"#.*", "", s)
    assert "@" not in code
    for m in re.finditer(r"location\s+(=|\^~|~\*?)?\s*(\S+)", code):
        assert "nyangstudio" in m.group(2) or m.group(2) == r"/\.", m.group(0)     # nothing outside /nyangstudio
    assert "location = /nyangstudio { return 301 /nyangstudio/; }" in code
    for prefix in ("/nyangstudio/ ", "/nyangstudio/api/ ", "/nyangstudio/agent/ "):
        assert f"location ^~ {prefix}" in code                                       # regex locations can't steal them
    assert code.count("rewrite ^/nyangstudio(/.*)$ $1 break;") == 5
    assert "proxy_pass http://127.0.0.1:8787;" in code and "127.0.0.1:8788" not in code
    assert "proxy_buffering off;" in code and "events/stream" in code
    assert "zone=nyang_studio_login" in code and "limit_req_status 429;" in code
    assert "(docs|redoc|openapi" in code
    for banned in ("server {", "listen", "ssl_certificate", "Strict-Transport-Security", "server_name"):
        assert banned not in code                       # cert, listen and HSTS stay the existing site's


@pytest.mark.parametrize("bad", ["nyangstudio", "/nyang studio", "/../etc", "/x;y"])
def test_base_path_must_be_simple(bad):
    with pytest.raises(SystemExit):
        na.render("x", bad, "/var/www/x", "8787", "8787")


def test_shared_nginx_conf_only_adds_our_zones():
    lines = [l for l in (LITE / "nginx-ratelimit.conf").read_text().splitlines() if l and not l.startswith("#")]
    assert lines and all(re.match(r"limit_req_zone \$binary_remote_addr zone=nyang_studio_\w+:", l) for l in lines)


def test_scripts_parse_and_stay_in_their_lane():
    for f in ("nyang-studio.sh", "run.sh"):
        subprocess.run(["bash", "-n", str(LITE / f)], check=True)
    sh = (LITE / "nyang-studio.sh").read_text()
    code = "\n".join(l for l in sh.splitlines() if not l.lstrip().startswith("#"))
    assert "crontab" not in code and "systemctl enable" not in code
    assert "pm2 delete all" not in code and "pm2 kill" not in code and "pm2 stop all" not in code
    assert re.search(r'ask "[^"]*pm2 save', code)
    assert "nginx -t" in code and "restart nginx" not in code and "certbot" not in code
    assert re.search(r"publish\(\) \{\n  verify\n", code)            # going public always runs the checks first
    assert "backup_site" in code.split("publish() {", 1)[1].split("\n}\n", 1)[0]
    eco = (LITE / "ecosystem.config.js").read_text()
    assert set(re.findall(r"name: '([^']+)'", eco)) == {"nyang-studio", "nyang-studio-agent"}
    assert "--host 127.0.0.1" in (LITE / "run.sh").read_text()


def test_cookie_path_follows_base_path(monkeypatch):
    from nyang_studio.basepath import base_path, public_url
    monkeypatch.setenv("NYANG_BASE_PATH", "/nyangstudio/")
    assert base_path() == "/nyangstudio" and public_url(HOST) == "https://aimon.teamzsoft.com/nyangstudio"
    monkeypatch.setenv("NYANG_BASE_PATH", "/../x")
    with pytest.raises(ValueError):
        base_path()


def test_non_ascii_tokens_are_refused_not_crashed(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from test_durable_security import make
    c, app, emp = make(tmp_path)
    bad = "서버".encode().decode("latin-1")
    assert c.get("/api/v1/runner/commands?workspace=live", headers={"X-Runner-Token": bad.encode("latin-1")}).status_code == 401


def test_public_port_picks_the_right_server_block():
    site = SITE.replace("listen 443 ssl; # managed by Certbot", "listen 4433 ssl;") + (
        "server {\n    listen 443 ssl;\n    server_name aimon.teamzsoft.com;\n    location / { return 200; }\n}\n")
    assert len(na.https_server_blocks(site, HOST, 4433)) == 1
    out = na.attach(site, HOST, "/etc/nginx/snippets/nyang-studio.conf", 4433)
    first_block_end = out.index("listen 80")
    assert out.index("nyang-studio BEGIN") < first_block_end            # went into the 4433 block, not the 443 one
    assert na.detach(out) == site


def test_public_port_is_an_allowed_origin_and_in_printed_addresses(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from nyang_studio.api.app import create_app
    from nyang_studio.basepath import public_url
    monkeypatch.setenv("NYANG_PUBLIC_PORT", "4433")
    monkeypatch.setenv("NYANG_BASE_PATH", "/nyangstudio")
    assert public_url(HOST) == "https://aimon.teamzsoft.com:4433/nyangstudio"
    key = tmp_path / "k"; key.write_text("A" * 43 + "="); key.chmod(0o600)
    monkeypatch.setenv("NYANG_MASTER_KEY_FILE", str(key))
    monkeypatch.setenv("NYANG_BACKUP_ON_START", "0")
    app = create_app(data_dir=str(tmp_path / "d"), public_host=HOST, runner_token="t" * 32)
    c = TestClient(app, base_url=f"https://{HOST}")
    body = {"password": "nope-nope-nope"}
    assert c.post("/api/v1/auth/login", json=body, headers={"Origin": f"https://{HOST}:4433"}).status_code != 403
    assert c.post("/api/v1/auth/login", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    monkeypatch.setenv("NYANG_PUBLIC_PORT", "44x")
    with pytest.raises(ValueError):
        public_url(HOST)
