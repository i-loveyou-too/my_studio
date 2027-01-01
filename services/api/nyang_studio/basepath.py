"""Where the Studio lives under its public host, e.g. /nyangstudio (nginx strips it before the API sees a request).

Only the cookie path and the addresses the Studio prints use it. Empty means the host's root.
"""
import os
import re


def base_path() -> str:
    raw = (os.environ.get("NYANG_BASE_PATH") or "").strip().rstrip("/")
    if raw and not re.fullmatch(r"(/[a-z0-9][a-z0-9_-]*)+", raw):
        raise ValueError(f"NYANG_BASE_PATH는 /nyangstudio 같은 모양이어야 해요: {raw!r}")
    return raw


def public_port() -> int:
    """The HTTPS port people type, e.g. 4433 for https://aimon.teamzsoft.com:4433/. 443 when unset."""
    raw = (os.environ.get("NYANG_PUBLIC_PORT") or "443").strip()
    if not raw.isdigit() or not 1 <= int(raw) <= 65535:
        raise ValueError(f"NYANG_PUBLIC_PORT는 숫자 포트여야 해요: {raw!r}")
    return int(raw)


def public_origin(host: str) -> str:
    port = public_port()
    return f"https://{host}" if port == 443 else f"https://{host}:{port}"


def public_url(host: str) -> str:
    return public_origin(host) + base_path()
