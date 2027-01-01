"""Agent link server: lets an outside agent such as Pickle pick up tasks the user handed to
it in Studio, report status and send results back.

Why a separate server: Pickle runs in its own cloud, so it can only reach a public HTTPS
address (a tunnel the user sets up). Only this small app goes behind that tunnel, never
the main Studio API. It sees one thing: the agent_tasks the user created for the friend
the key belongs to. No chat history, files, quotas, sessions or other friends.

Quota rule: this server never calls any AI and never wakes Pickle. It only answers when
Pickle calls it, which happens when the user uses Pickle ("냥's 작업실 확인해 줘") or a
schedule the user made inside Pickle (that spends Pickle's own usage, so Studio's docs
do not suggest one).

Two doors, same four tools (list_tasks, get_task, report_status, submit_result):
- REST: POST /agent/v1/tools/{tool} with Authorization: Bearer nyl_…  (the documented way
  Pickle uses a key kept in its vault, per BizSpring's and Crosswalk's Pickle guides)
- MCP (Streamable HTTP, JSON responses, stateless): POST /mcp with the same Bearer key.
  OAuth approval pages are not implemented, so an MCP client that only does OAuth will
  not connect; use the REST door then.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from ..basepath import public_url
from ..chat.storage import ChatDB
from . import tokens

MCP_PROTOCOL = "2025-06-18"
MAX_BODY = 64 * 1024
MAX_RESULT = 20000
MAX_NOTE = 500
RATE_PER_MIN = 60
OPEN_STATUSES = ("waiting", "received", "working", "needs_owner", "blocked")
REPORTABLE = ("received", "working", "needs_owner", "blocked")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

TOOLS = [
    {"name": "list_tasks", "description": "냥's 작업실에서 주인이 이 에이전트에게 맡긴, 아직 끝나지 않은 일 목록",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "get_task", "description": "맡긴 일 하나의 내용. 처음 읽으면 상태가 received가 돼요",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"}}, "required": ["task_id"],
                     "additionalProperties": False}},
    {"name": "report_status", "description": "진행 상태 알리기. status는 received / working / needs_owner / blocked",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"},
                                                      "status": {"type": "string", "enum": list(REPORTABLE)},
                                                      "note": {"type": "string", "maxLength": MAX_NOTE}},
                     "required": ["task_id", "status"], "additionalProperties": False}},
    {"name": "submit_result", "description": "결과 보내기. 보내면 그 일은 끝난 것으로 표시돼요",
     "inputSchema": {"type": "object", "properties": {"task_id": {"type": "string"},
                                                      "text": {"type": "string", "maxLength": MAX_RESULT}},
                     "required": ["task_id", "text"], "additionalProperties": False}},
]

GUIDE = """냥's 작업실 에이전트 연결 (agent link)

이 주소는 냥's 작업실 주인이 당신(에이전트)에게 맡긴 일만 보여 줍니다.
주인이 "냥's 작업실 확인해 줘"라고 할 때만 확인해 주세요. 스스로 반복 확인 일정을 만들지 마세요.

인증: Authorization: Bearer <주인이 만든 nyl_ 키> (볼트에 저장된 비밀값으로 보내기)

REST: POST {base}/agent/v1/tools/<도구> , 본문은 JSON 인자
  list_tasks {}                         → 아직 안 끝난 일 목록
  get_task {"task_id"}                  → 일 내용 (처음 읽으면 received)
  report_status {"task_id","status","note"}  status: received | working | needs_owner | blocked
  submit_result {"task_id","text"}      → 결과 보내기 (끝남)
MCP: POST {base}/mcp (Streamable HTTP, 같은 Bearer 키), 같은 네 가지 도구

결제·가입·발행·외부 발송처럼 비용이나 공개가 따르는 일은 하지 말고 needs_owner로 알려 주세요.
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(s: Any, limit: int) -> str:
    return _CTRL.sub("", str(s or ""))[:limit]


class ToolError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.status = code, status


class AgentLink:
    def __init__(self, db: ChatDB):
        self.db = db
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def enabled(self) -> bool:
        return bool((self.db.kv_get("settings") or {}).get("agent_link_enabled"))

    def auth(self, header: Optional[str]) -> dict:
        tok = header[7:].strip() if header and header.lower().startswith("bearer ") else None
        who = tokens.lookup(self.db, tok)
        if not who:
            raise ToolError("unauthorized", "키가 없거나 만료·취소됐어요", 401)
        now = time.monotonic()
        with self._lock:
            q = [t for t in self._hits.get(who["ref"], []) if now - t < 60]
            if len(q) >= RATE_PER_MIN:
                raise ToolError("rate_limited", "잠시 후 다시 불러 주세요", 429)
            q.append(now)
            self._hits[who["ref"]] = q
        return who

    def _task(self, who: dict, task_id: Any) -> tuple:
        r = self.db.q("SELECT id, title, body, status, status_note, created_at, updated_at FROM agent_tasks "
                                 "WHERE id=? AND agent=? AND employee_id=?",
                                 (str(task_id or ""), who["agent"], who["employee_id"])).fetchone()
        if not r:
            raise ToolError("task_not_found", "그런 일이 없어요", 404)
        return r

    def _event(self, who: dict, task_id: str, kind: str, text: str, status: str, note: Optional[str]) -> None:
        with self.db.tx():
            self.db.q("UPDATE agent_tasks SET status=?, status_note=?, updated_at=? WHERE id=?",
                                 (status, note, _now(), task_id))
            self.db.q("INSERT INTO agent_events(task_id, token_ref, kind, text, created_at) VALUES (?,?,?,?,?)",
                                 (task_id, who["ref"], kind, text, _now()))

    def call(self, who: dict, tool: str, args: dict) -> dict:
        if not isinstance(args, dict):
            raise ToolError("bad_args", "인자는 JSON 객체예요")
        if tool == "list_tasks":
            rows = self.db.q(
                f"SELECT id, title, status, created_at FROM agent_tasks WHERE agent=? AND employee_id=? "
                f"AND status IN ({','.join('?' * len(OPEN_STATUSES))}) ORDER BY created_at",
                (who["agent"], who["employee_id"], *OPEN_STATUSES)).fetchall()
            return {"tasks": [dict(zip(("task_id", "title", "status", "created_at"), r)) for r in rows]}
        if tool == "get_task":
            r = self._task(who, args.get("task_id"))
            if r[3] == "waiting":
                self._event(who, r[0], "status", "received: 피클이 일을 가져갔어요", "received", None)
            return {"task_id": r[0], "title": r[1], "body": r[2], "status": "received" if r[3] == "waiting" else r[3],
                    "created_at": r[5], "rules": "비용·가입·발행·외부 발송은 하지 말고 needs_owner로 알려 주세요"}
        if tool == "report_status":
            r = self._task(who, args.get("task_id"))
            st = args.get("status")
            if st not in REPORTABLE:
                raise ToolError("bad_status", f"status는 {', '.join(REPORTABLE)} 중 하나예요")
            if r[3] in ("done", "cancelled"):
                raise ToolError("task_closed", "이미 끝난 일이에요", 409)
            note = _clean(args.get("note"), MAX_NOTE)
            self._event(who, r[0], "status", f"{st}: {note}" if note else st, st, note or None)
            return {"task_id": r[0], "status": st}
        if tool == "submit_result":
            r = self._task(who, args.get("task_id"))
            if r[3] in ("done", "cancelled"):
                raise ToolError("task_closed", "이미 끝난 일이에요", 409)
            text = _clean(args.get("text"), MAX_RESULT).strip()
            if not text:
                raise ToolError("empty_result", "결과 내용이 비어 있어요")
            self._event(who, r[0], "result", text, "done", None)
            return {"task_id": r[0], "status": "done"}
        raise ToolError("unknown_tool", f"{tool} 도구는 없어요", 404)


def create_agent_app(db: ChatDB, public_host: Optional[str] = None) -> FastAPI:
    app = FastAPI(title="냥's 작업실 agent link", docs_url=None, redoc_url=None, openapi_url=None)
    link = AgentLink(db)
    hosts = {"127.0.0.1", "localhost", "::1"} | ({public_host.lower()} if public_host else set())
    app.state.link = link

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").lower()
        name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        if name not in hosts:
            return JSONResponse({"error": {"code": "bad_host"}}, status_code=421)
        if request.method == "OPTIONS":
            return Response(status_code=405)  # no CORS: browsers can't call this
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            return JSONResponse({"error": {"code": "too_large"}}, status_code=413)
        if request.url.path != "/agent/v1/guide" and not link.enabled():
            return JSONResponse({"error": {"code": "agent_link_off", "message": "주인이 에이전트 연결을 꺼 두었어요"}},
                                status_code=503)
        return await call_next(request)

    @app.get("/agent/v1/guide", response_class=PlainTextResponse)
    def guide(request: Request):
        base = public_url(public_host) if public_host else str(request.base_url).rstrip("/")
        return GUIDE.replace("{base}", base)

    @app.post("/agent/v1/tools/{tool}")
    async def rest_tool(tool: str, request: Request):
        try:
            who = link.auth(request.headers.get("authorization"))
            raw = await request.body()
            args = json.loads(raw) if raw.strip() else {}
            return link.call(who, tool, args)
        except ToolError as e:
            return JSONResponse({"error": {"code": e.code, "message": str(e)}}, status_code=e.status)
        except json.JSONDecodeError:
            return JSONResponse({"error": {"code": "bad_json"}}, status_code=400)

    @app.get("/mcp")
    def mcp_get():
        return Response(status_code=405, headers={"Allow": "POST"})  # no server-initiated stream

    @app.post("/mcp")
    async def mcp(request: Request):
        try:
            who = link.auth(request.headers.get("authorization"))
        except ToolError as e:
            return JSONResponse({"error": {"code": e.code, "message": str(e)}}, status_code=e.status,
                                headers={"WWW-Authenticate": 'Bearer realm="nyang-agent-link"'})
        try:
            msg = json.loads(await request.body())
        except json.JSONDecodeError:
            return JSONResponse(_rpc_err(None, -32700, "parse error"), status_code=400)
        if not isinstance(msg, dict):
            return JSONResponse(_rpc_err(None, -32600, "one JSON-RPC message per request"), status_code=400)
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:  # notification (e.g. notifications/initialized)
            return Response(status_code=202)
        if method == "initialize":
            return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": MCP_PROTOCOL, "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "nyang-studio-agent-link", "version": "0.2.0"},
                "instructions": "주인이 확인해 달라고 할 때만 list_tasks를 불러 주세요. 스스로 반복 확인하지 마세요."}})
        if method == "ping":
            return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": {}})
        if method == "tools/list":
            return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}})
        if method == "tools/call":
            try:
                out = link.call(who, str(params.get("name")), params.get("arguments") or {})
                return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                    "structuredContent": out, "isError": False}})
            except ToolError as e:
                return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": {
                    "content": [{"type": "text", "text": f"{e.code}: {e}"}], "isError": True}})
        return JSONResponse(_rpc_err(mid, -32601, f"{method} not supported"))

    return app


def _rpc_err(mid: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def app_from_env() -> FastAPI:
    from pathlib import Path
    root = Path(os.environ.get("NYANG_DATA_DIR") or (Path.home() / ".nyang-studio" / "data"))
    return create_agent_app(ChatDB(root / "live" / "nyang.db"), os.environ.get("NYANG_AGENT_PUBLIC_HOST") or os.environ.get("NYANG_PUBLIC_HOST"))


class Combined:
    """One process for the Studio API and the agent link (saves ~50 MB on a small server).
    /agent/* and /mcp go to the agent link, with its own Host check and Bearer keys;
    everything else goes to the Studio API and its session guard."""

    def __init__(self, main_app, agent_app):
        self.main, self.agent = main_app, agent_app

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope["type"] in ("http", "websocket") else ""
        target = self.agent if (path.startswith("/agent/") or path == "/mcp") else self.main
        return await target(scope, receive, send)
