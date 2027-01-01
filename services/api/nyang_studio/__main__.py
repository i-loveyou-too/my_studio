"""냥's 작업실 command line. Nothing here calls an AI model.

  python -m nyang_studio start                  everything on this Mac at once: server + Runner + browser
  python -m nyang_studio init                   folders + runner token (0600)
  python -m nyang_studio serve                  Studio API on 127.0.0.1:8787 (history kept in SQLite)
  python -m nyang_studio pair                   one-time code to connect this Mac's browser
  python -m nyang_studio logout-all             disconnect every paired browser
  python -m nyang_studio backup | backups | restore FILE
  python -m nyang_studio agent-link             agent link for Pickle on 127.0.0.1:8788 (off until you enable it)
  python -m nyang_studio agent-token create --friend 피클 | list | revoke REF | revoke-all
  python -m nyang_studio set-password | runner-token [--rotate] | set-secret crosswalk_key   (server)
"""
from __future__ import annotations

import argparse
import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

HOME = Path(os.environ.get("NYANG_HOME") or Path.home() / ".nyang-studio")
REPO = Path(__file__).resolve().parents[3]
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _data_dir(a) -> Path:
    return Path(getattr(a, "data_dir", None) or os.environ.get("NYANG_DATA_DIR") or HOME / "data")


def _token_file() -> Path:
    return Path(os.environ.get("NYANG_RUNNER_TOKEN_FILE") or HOME / "runner-token")


def _read_token() -> str:
    f = _token_file()
    if not f.exists():
        raise SystemExit(f"{f}가 없어요. 먼저 python -m nyang_studio init 을 실행해 주세요")
    if f.stat().st_mode & 0o077:
        raise SystemExit(f"{f}: 다른 사용자가 읽을 수 있어요. chmod 600 {f}")
    return f.read_text().strip()


def _db(a):
    """Server: NYANG_DATABASE_URL (PostgreSQL). Mac-only: SQLite under the data folder."""
    from .chat.storage import open_db
    return open_db(str(_data_dir(a)))


def _server() -> bool:
    """Server mode (냥핸드 서버): a public host or PostgreSQL. Secrets and the runner token live encrypted in the DB."""
    return bool(os.environ.get("NYANG_DATABASE_URL") or os.environ.get("NYANG_PUBLIC_HOST"))


def _bind_ok(host: str) -> bool:
    # inside the container 0.0.0.0 is fine: compose publishes the port on the host's 127.0.0.1 only
    return host in LOOPBACK or (host == "0.0.0.0" and os.environ.get("NYANG_IN_CONTAINER") == "1")


def _secrets(db):
    from .chat.secrets_store import Secrets, load_master_key
    return Secrets(db, load_master_key(None if _server() else HOME / "data" / "master-key"))


def cmd_init(a) -> None:
    for d in (HOME, HOME / "data", HOME / "logs", HOME / "worktrees"):
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
    f = _token_file()
    if not f.exists():
        f.write_text(secrets.token_urlsafe(32))
        os.chmod(f, 0o600)
        print(f"Runner 토큰을 만들었어요: {f}")
    else:
        print(f"Runner 토큰이 이미 있어요: {f}")
    _db(a).close()
    print(f"기록 저장소: {_data_dir(a) / 'live' / 'nyang.db'}")


def _default_ui() -> str | None:
    """On the Mac the screen comes with the repository. On a server nginx serves it (or NYANG_UI_DIR)."""
    ui = REPO / "apps" / "web"
    return str(ui) if not _server() and (ui / "index.html").is_file() else None


def _answers(port: int) -> bool:
    """Is a Studio server already listening on this Mac?"""
    import urllib.request
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/v1/auth/session", timeout=2) as r:
            return b'"paired"' in r.read(2000)
    except OSError:
        return False


def _runner_recent(a) -> bool:
    from datetime import datetime, timezone
    db = _db(a)
    try:
        at = db.kv_get("runner_seen_at")
    finally:
        db.close()
    return bool(at) and (datetime.now(timezone.utc) - datetime.fromisoformat(at)).total_seconds() < 60


def cmd_start(a) -> None:
    """Server + Runner (chat on) + a paired browser, until Ctrl+C. No AI model is called by any of it."""
    if _server():
        raise SystemExit("start는 Mac에서만 써요. 서버는 deploy/lite 안내를 따라 주세요")
    cmd_init(a)
    path = os.pathsep.join([str(REPO / "services" / "api"), str(REPO / "runner")])
    env = {**os.environ, "PYTHONPATH": path, "NYANG_RUNNER_TOKEN_FILE": str(_token_file())}
    kids: list[tuple[str, subprocess.Popen]] = []

    def leave(*_):  # closing the Terminal window must stop the server and the Runner too
        raise KeyboardInterrupt
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, leave)
    try:
        if not _answers(a.port):
            kids.append(("작업실 서버", subprocess.Popen([sys.executable, "-s", "-m", "nyang_studio", "serve", "--port", str(a.port)], env=env)))
            for _ in range(60):
                if _answers(a.port):
                    break
                if kids[0][1].poll() is not None:
                    raise SystemExit(f"서버가 켜지지 않았어요. 위 글을 확인해 주세요 (다른 프로그램이 {a.port}번을 쓰고 있으면 --port로 바꿔요)")
                time.sleep(0.5)
            else:
                raise SystemExit("서버가 30초 안에 켜지지 않았어요")
        if kids or not _runner_recent(a):
            flags = ["--chat", "--notify", *(["--allow-claude-transcripts"] if a.allow_claude_transcripts else [])]
            kids.append(("Mac Runner", subprocess.Popen([sys.executable, "-s", "-m", "nyang_runner", "--server",
                                                         f"http://127.0.0.1:{a.port}", *flags], env=env)))
        from .api.security import new_pairing_code
        db = _db(a)
        url = f"http://127.0.0.1:{a.port}/#pair={new_pairing_code(db)}"
        db.close()
        print(f"\n작업실 주소: {url}\n(이 링크는 10분 동안 한 번만 쓸 수 있어요)")
        if not a.no_open:
            import webbrowser
            webbrowser.open(url)
        if not kids:
            print("서버와 Runner가 이미 켜져 있어서 화면만 열었어요.")
            return
        print("이 창을 열어 두면 작업실이 계속 켜져 있어요. 끄려면 Ctrl+C를 누르세요.\n", flush=True)
        while True:
            for name, p in kids:
                if p.poll() is not None:
                    raise SystemExit(f"{name}이(가) 꺼졌어요. 다시 켜 주세요")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n작업실을 껐어요.")
    finally:
        for _, p in reversed(kids):
            p.terminate()
        for _, p in kids:
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                p.kill()


def cmd_serve(a) -> None:
    if not _bind_ok(a.host):
        raise SystemExit("API는 127.0.0.1(또는 컨테이너 안 0.0.0.0)에만 열어요. 바깥 공개는 HTTPS 리버스 프록시로 해요")
    import uvicorn
    from .api.app import create_app
    token = None if _server() else _read_token()  # server: the encrypted runner token in the database
    ui = a.ui_dir or _default_ui()
    app = create_app(runner_token=token, data_dir=str(_data_dir(a)), ui_dir=ui)
    target = app
    if a.with_agent_link:
        from .agentlink.server import Combined, create_agent_app
        target = Combined(app, create_agent_app(app.state.live_db, os.environ.get("NYANG_PUBLIC_HOST")))
    if ui is None and not _server():
        print("화면 파일(apps/web)을 찾지 못했어요. --ui-dir로 알려 주세요")
    print(f"냥's 작업실 API: {a.host}:{a.port}" + (" (+ agent link)" if a.with_agent_link else ""))
    uvicorn.run(target, host=a.host, port=a.port, log_level="warning", access_log=False, proxy_headers=True,
                forwarded_allow_ips=os.environ.get("NYANG_TRUSTED_PROXY", "127.0.0.1"),
                limit_concurrency=int(os.environ.get("NYANG_MAX_CONNECTIONS", "64")), timeout_keep_alive=5)


def cmd_set_password(a) -> None:
    import getpass
    from .api.security import set_password
    pw = getpass.getpass("새 비밀번호 (10자 이상, 화면에 안 보여요): ")
    if pw != getpass.getpass("한 번 더: "):
        raise SystemExit("두 번 입력한 값이 달라요")
    set_password(_db(a), pw)
    print("비밀번호를 정했어요. 기존 로그인은 그대로예요 (모두 끊으려면 logout-all).")


def cmd_runner_token(a) -> None:
    db = _db(a)
    box = _secrets(db)
    if box.is_set("runner_token") and not a.rotate:
        raise SystemExit("Runner 토큰이 이미 있어요. 바꾸려면 --rotate (Mac의 토큰도 바꿔야 해요)")
    tok = secrets.token_urlsafe(32)
    box.set("runner_token", tok)
    print("Runner 토큰 (지금 한 번만 보여요). Mac의 ~/.nyang-studio/runner-token 파일에 넣어 주세요:")
    print(tok)
    print("서버를 다시 시작해야 새 토큰이 적용돼요.")


def cmd_set_secret(a) -> None:
    import getpass
    box = _secrets(_db(a))
    val = getpass.getpass(f"{a.name} 값 (화면에 안 보여요): ").strip()
    if len(val) < 8:
        raise SystemExit("값이 너무 짧아요")
    box.set(a.name, val)
    print(f"{a.name}을(를) 암호화해서 저장했어요. 서버를 다시 시작하면 적용돼요.")


def cmd_pair(a) -> None:
    from .api.security import new_pairing_code
    code = new_pairing_code(_db(a))
    print(f"연결 코드: {code}  (10분 동안 한 번만 쓸 수 있어요)")
    host = os.environ.get("NYANG_PUBLIC_HOST")
    if host:
        from .basepath import public_url
        print(f"휴대폰이나 PC 브라우저에서 이 주소를 열어 주세요: {public_url(host)}/#pair={code}")
    else:
        print(f"이 주소를 이 Mac의 브라우저에서 열어 주세요: http://127.0.0.1:{a.port}/#pair={code}")


def cmd_backup(a) -> None:
    print(_db(a).backup())


def cmd_backups(a) -> None:
    for b in _db(a).list_backups():
        print(b["file"], b["size"])


def cmd_restore(a) -> None:
    if os.environ.get("NYANG_DATABASE_URL"):
        raise SystemExit("PostgreSQL 기록은 pg_restore로 복구해요 (deploy/lite/nyang-studio.sh rollback --with-data)")
    from .chat.storage import restore
    print("서버를 먼저 멈췄는지 확인해 주세요 (launchctl bootout 또는 Ctrl+C).")
    print(restore(_data_dir(a) / "live" / "nyang.db", Path(a.file)))


def cmd_doctor(a) -> None:
    """Read-only check before going public: prints one line per item, exits 1 if anything blocks publishing."""
    import json
    from datetime import datetime, timezone
    from .agentlink import tokens
    from .basepath import base_path
    db = _db(a)
    ok = True

    def line(good: bool, text: str, blocking: bool = True) -> None:
        nonlocal ok
        ok = ok and (good or not blocking)
        print(("OK   " if good else ("막힘 " if blocking else "참고 ")) + text)

    host = os.environ.get("NYANG_PUBLIC_HOST")
    line(bool(host), f"공개 주소 NYANG_PUBLIC_HOST = {host or '(없음)'}")
    try:
        from .basepath import public_url
        line(True, f"경로 NYANG_BASE_PATH = {base_path() or '/'}")
        if host:
            line(True, f"바깥 주소 = {public_url(host)}/ (로그인 요청은 이 주소에서 온 것만 받아요)")
    except ValueError as e:
        line(False, str(e))
    key_file = os.environ.get("NYANG_MASTER_KEY_FILE")
    line(bool(key_file) and Path(key_file).is_file() and not (Path(key_file).stat().st_mode & 0o077),
         "암호화 키 파일이 있고 나만 읽을 수 있음 (600)")
    line(bool(db.kv_get("auth:password")), "로그인 비밀번호가 정해져 있음 (cli set-password)")
    try:
        box = _secrets(db)
        line(box.is_set("runner_token"), "Runner 토큰이 암호화돼 저장됨 (cli runner-token)", blocking=False)
        line(True, "Crosswalk 키: " + ("저장됨" if box.is_set("crosswalk_key") else "아직 없음 (나중에 화면에서)"), blocking=False)
    except Exception as e:  # noqa: BLE001 — a wrong key is exactly what we want to report
        line(False, f"비밀값을 열 수 없어요: {e}")
    on = bool((db.kv_get("settings") or {}).get("agent_link_enabled"))
    now = datetime.now(timezone.utc).isoformat()
    live = [t for t in tokens.listing(db) if not t["revoked_at"] and t["expires_at"] > now]
    line(True, f"피클 연결: {'켜짐' if on else '꺼짐 (기본)'}, 살아 있는 키 {len(live)}개", blocking=False)
    sessions = db.q("SELECT COUNT(*) FROM ui_sessions").fetchone()[0]
    line(True, f"연결된 기기 {sessions}개 (모두 끊기: cli logout-all)", blocking=False)
    print(json.dumps({"publish_ok": ok}))
    raise SystemExit(0 if ok else 1)


def cmd_logout_all(a) -> None:
    from .api.security import Security
    print(f"연결된 브라우저 {Security(db=_db(a)).revoke_all()}개를 끊었어요. 다시 쓰려면 pair 하세요")


def cmd_agent_link(a) -> None:
    import uvicorn
    from .agentlink.server import create_agent_app
    db = _db(a)
    on = bool((db.kv_get("settings") or {}).get("agent_link_enabled"))
    print(f"에이전트 연결: 127.0.0.1:{a.port}  ({'켜짐' if on else '꺼짐: 작업실 설정에서 켜야 응답해요'})")
    host = "0.0.0.0" if os.environ.get("NYANG_IN_CONTAINER") == "1" else "127.0.0.1"
    uvicorn.run(create_agent_app(db, a.public_host), host=host, port=a.port, log_level="warning", access_log=False,
                proxy_headers=False, limit_concurrency=32, timeout_keep_alive=5)


def cmd_agent_token(a) -> None:
    from .agentlink import tokens
    from .domain.models import ProviderKind
    from .store import Store
    db = _db(a)
    if a.action == "list":
        for t in tokens.listing(db):
            print(t["ref"], t["agent"], t["label"] or "-", "만료", t["expires_at"][:10],
                  "취소됨" if t["revoked_at"] else "사용 중", "마지막 사용", (t["last_used_at"] or "-")[:19])
    elif a.action == "revoke":
        print("취소했어요" if tokens.revoke(db, a.ref) else "그런 키가 없거나 이미 취소됐어요")
    elif a.action == "revoke-all":
        print(f"{tokens.revoke_all(db)}개 취소했어요")
    else:
        emps = Store().ws("live").employees.values()
        e = next((e for e in emps if e.display_name == a.friend or str(e.id) == a.friend), None)
        relay = (ProviderKind.PICKLE, ProviderKind.MUSE, ProviderKind.CHATGPT_DOTS)
        if not e or e.primary_provider not in relay:
            raise SystemExit("피클·뮤즈·Dots 친구 이름을 적어 주세요: " +
                             ", ".join(x.display_name for x in emps if x.primary_provider in relay))
        t = tokens.create(db, e.primary_provider.value, str(e.id), a.label or e.display_name, a.days)
        print("이 키는 지금 한 번만 보여요. 피클의 비밀값(볼트)에 저장하고, 이 화면은 닫아 주세요:")
        print(t["token"])
        print(f"키 이름(ref): {t['ref']}  만료: {t['expires_at'][:10]}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m nyang_studio")
    ap.add_argument("--data-dir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    st = sub.add_parser("start")
    st.add_argument("--port", type=int, default=8787)
    st.add_argument("--no-open", action="store_true", help="do not open the browser")
    st.add_argument("--allow-claude-transcripts", action="store_true")
    s = sub.add_parser("serve")
    s.add_argument("--host", default=os.environ.get("NYANG_BIND", "127.0.0.1"))
    s.add_argument("--port", type=int, default=8787)
    s.add_argument("--ui-dir", default=os.environ.get("NYANG_UI_DIR"))
    s.add_argument("--with-agent-link", action="store_true",
                   help="serve the Pickle agent link from the same process (/agent, /mcp)")
    p = sub.add_parser("pair")
    p.add_argument("--port", type=int, default=8787)
    sub.add_parser("logout-all")
    sub.add_parser("doctor")
    sub.add_parser("set-password")
    rt = sub.add_parser("runner-token")
    rt.add_argument("--rotate", action="store_true")
    ss = sub.add_parser("set-secret")
    ss.add_argument("name", choices=["crosswalk_key"])
    sub.add_parser("backup")
    sub.add_parser("backups")
    r = sub.add_parser("restore")
    r.add_argument("file")
    al = sub.add_parser("agent-link")
    al.add_argument("--port", type=int, default=8788)
    al.add_argument("--public-host", default=os.environ.get("NYANG_AGENT_PUBLIC_HOST") or os.environ.get("NYANG_PUBLIC_HOST"))
    at = sub.add_parser("agent-token")
    at.add_argument("action", choices=["create", "list", "revoke", "revoke-all"])
    at.add_argument("ref", nargs="?")
    at.add_argument("--friend", default="")
    at.add_argument("--label", default="")
    at.add_argument("--days", type=int, default=30)
    a = ap.parse_args(argv)
    {"init": cmd_init, "start": cmd_start, "serve": cmd_serve, "pair": cmd_pair, "backup": cmd_backup, "backups": cmd_backups,
     "restore": cmd_restore, "logout-all": cmd_logout_all, "set-password": cmd_set_password,
     "runner-token": cmd_runner_token, "set-secret": cmd_set_secret, "agent-link": cmd_agent_link, "agent-token": cmd_agent_token, "doctor": cmd_doctor}[a.cmd](a)


if __name__ == "__main__":
    main(sys.argv[1:])
