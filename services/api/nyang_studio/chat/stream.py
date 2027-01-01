"""Turn provider output for a Studio-owned chat into ChatEvents (text is kept here,
unlike the observe adapters, because the user is reading this conversation).

ChatEvent kinds: session.bound, assistant.delta, assistant.message, tool.started,
tool.completed, approval.requested, progress.plan, artifact.diff, run.completed,
run.failed, run.interrupted, turn.started, notice.
"""
from __future__ import annotations

import json
from typing import Any, Iterable

ChatEvent = dict[str, Any]


def runner(m: dict) -> list[ChatEvent]:
    """Notes the Runner itself adds next to the provider's messages ({"nyang_runner": …})."""
    kind, msg = m.get("nyang_runner"), str(m.get("message") or "")[:600]
    if kind == "failed":
        return [{"kind": "run.failed", "message": msg}]
    if kind == "interrupted":
        return [{"kind": "run.interrupted"}]
    return [{"kind": "notice", "message": msg}] if kind == "notice" and msg else []


CLI_NAME = {"codex": "Codex", "claude_code": "Claude Code", "antigravity": "Antigravity"}
CLI_CMD = {"codex": "codex", "claude_code": "claude", "antigravity": "agy"}


def explain(provider: str, message: str) -> str:
    """What the user can do about a failure, in plain words. Empty when we can only show the original."""
    low, name, cmd = message.lower(), CLI_NAME.get(provider, provider), CLI_CMD.get(provider, "")
    if "cli_missing" in low:
        return f"이 Mac에서 {name}({cmd})를 찾지 못했어요. 설치한 뒤 Runner를 다시 켜 주세요."
    if "ticket expired" in low:
        return "보낸 지 2분이 지나서 실행하지 않았어요. Runner가 꺼져 있었다면 켠 뒤 다시 보내 주세요."
    if "outside the folders allowed" in low:
        return "이 Mac의 Runner가 허용한 폴더 밖이라 실행하지 않았어요. Runner의 --roots에 폴더를 더해 주세요."
    if "no valid ticket" in low or "command changed" in low:
        return "서버와 Runner의 토큰이 서로 달라요. Runner 토큰을 다시 맞춰 주세요."
    if any(w in low for w in ("usage limit", "rate limit", "rate_limit", "limit reached", "hit your limit", "quota", "resource_exhausted", "429")):
        return f"{name} 구독 한도를 다 썼어요. 한도가 다시 차면 보내거나 다른 친구에게 맡겨 주세요."
    if any(w in low for w in ("not logged in", "please run /login", "unauthorized", "authentication", "auth required", "401", "sign in", "log in", "login")):
        return f"{name} 로그인이 필요해요. Mac 터미널에서 {cmd}를 열어 구독 계정으로 로그인한 뒤 다시 보내 주세요."
    return ""


def codex(msgs: Iterable[dict]) -> list[ChatEvent]:
    out: list[ChatEvent] = []
    for m in msgs:
        method, p, res = m.get("method"), m.get("params") or {}, m.get("result")
        if method is None and isinstance(res, dict) and isinstance(res.get("thread"), dict):
            out.append({"kind": "session.bound", "ref": res["thread"]["id"]})
        elif method == "turn/started":
            out.append({"kind": "turn.started", "turn_id": (p.get("turn") or {}).get("id")})
        elif method == "item/agentMessage/delta":
            out.append({"kind": "assistant.delta", "item_id": p.get("itemId"), "text": p.get("delta", "")})
        elif method == "item/completed" and (p.get("item") or {}).get("type") == "agentMessage":
            out.append({"kind": "assistant.message", "item_id": p["item"].get("id"), "text": p["item"].get("text", "")})
        elif method in ("item/started", "item/completed"):
            it = p.get("item") or {}
            if it.get("type") in ("commandExecution", "fileChange", "mcpToolCall", "webSearch", "dynamicToolCall"):
                out.append({"kind": "tool.started" if method == "item/started" else "tool.completed",
                            "item_id": it.get("id"), "tool": it.get("type"),
                            "summary": _cmd(it.get("command")) if it.get("type") == "commandExecution" else it.get("type"),
                            "status": it.get("status")})
        elif method in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval",
                        "item/permissions/requestApproval"):
            out.append({"kind": "approval.requested", "request_id": m.get("id"), "action": method.split("/")[1],
                        "reason": p.get("reason"), "command": _cmd(p.get("command")),
                        "options": ["approve", "approve_session", "deny"]})
        elif method == "turn/plan/updated":
            out.append({"kind": "progress.plan", "plan": p.get("plan"), "explanation": p.get("explanation")})
        elif method == "turn/diff/updated":
            out.append({"kind": "artifact.diff", "diff": p.get("diff", "")})
        elif method == "turn/completed":
            turn = p.get("turn") or {}
            k = {"interrupted": "run.interrupted", "failed": "run.failed"}.get(turn.get("status"), "run.completed")
            msg = (turn.get("error") or {}).get("message")
            out.append({"kind": k, **({"message": str(msg)[:600]} if msg and k == "run.failed" else {})})
        elif method == "error" and not p.get("willRetry"):
            out.append({"kind": "run.failed", "message": ((p.get("error") or {}).get("message") or "")[:500]})
    return out


def claude(msgs: Iterable[dict]) -> list[ChatEvent]:
    out: list[ChatEvent] = []
    for m in msgs:
        t = m.get("type")
        if t == "system" and m.get("subtype") == "init":
            out.append({"kind": "session.bound", "ref": m.get("session_id")})
            out.append({"kind": "turn.started"})
        elif t == "stream_event":
            ev = m.get("event") or {}
            d = ev.get("delta") or {}
            if ev.get("type") == "content_block_delta" and d.get("type") == "text_delta":
                out.append({"kind": "assistant.delta", "text": d.get("text", "")})
        elif t == "assistant":
            content = (m.get("message") or {}).get("content") or []
            text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
            if text:
                out.append({"kind": "assistant.message", "text": text})
            for b in content:
                if b.get("type") == "tool_use":
                    inp = b.get("input") or {}
                    out.append({"kind": "tool.started", "item_id": b.get("id"), "tool": b.get("name"),
                                "summary": inp.get("command") or inp.get("file_path") or b.get("name")})
        elif t == "user":
            for b in (m.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    out.append({"kind": "tool.completed", "item_id": b.get("tool_use_id"),
                                "status": "failed" if b.get("is_error") else "completed"})
        elif t == "control_request" and (m.get("request") or {}).get("subtype") == "can_use_tool":
            out.append(_claude_ask(m))
        elif t == "result":
            ok = not m.get("is_error") and m.get("subtype") in (None, "success")
            why = m.get("result") or "\n".join(str(e) for e in m.get("errors") or []) or m.get("subtype")
            out.append({"kind": "run.completed" if ok else "run.failed", **({} if ok else {"message": str(why or "")[:600]}),
                        "cost_estimate_usd": m.get("total_cost_usd"), "denied": m.get("permission_denials")})
    return out


def _claude_ask(m: dict) -> ChatEvent:
    r = m["request"]
    tool, inp = str(r.get("tool_name") or "도구"), r.get("input") if isinstance(r.get("input"), dict) else {}
    label = {"Write": "파일 만들기", "Edit": "파일 고치기", "MultiEdit": "파일 고치기", "NotebookEdit": "노트북 고치기",
             "Bash": "명령 실행", "WebFetch": "웹 페이지 열기", "WebSearch": "웹 검색", "Read": "파일 읽기"}.get(tool, tool)
    target = inp.get("command") or inp.get("file_path") or inp.get("notebook_path") or inp.get("url") or inp.get("query")
    if target is None:
        target = json.dumps(inp, ensure_ascii=False) if inp else ""
    if "old_string" in inp or "new_string" in inp:
        detail = "\n".join([f"- {x}" for x in str(inp.get("old_string") or "").splitlines()] +
                           [f"+ {x}" for x in str(inp.get("new_string") or "").splitlines()])
    else:
        detail = str(inp.get("content") or "")
    session = any(isinstance(s, dict) and (s.get("type") == "addDirectories" or (s.get("type") == "setMode" and s.get("mode") == "acceptEdits")
                                           or (s.get("type") == "addRules" and s.get("behavior") == "allow"))
                  for s in r.get("permission_suggestions") or [])
    return {"kind": "approval.requested", "request_id": m.get("request_id"), "action": label, "reason": label,
            "command": str(target)[:4000], "detail": detail[:20000], "why": str(r.get("decision_reason") or "")[:300],
            "options": ["approve", *(["approve_session"] if session else []), "deny"]}


def agy(msgs: Iterable[dict]) -> list[ChatEvent]:
    out: list[ChatEvent] = []
    for m in msgs:
        method, p, res = m.get("method"), m.get("params") or {}, m.get("result")
        if method is None and isinstance(res, dict):
            if res.get("sessionId"):
                out.append({"kind": "session.bound", "ref": res["sessionId"]})
            if "stopReason" in res:
                sr = res["stopReason"]
                out.append({"kind": "run.interrupted" if sr == "cancelled" else
                            ("run.failed" if sr == "refusal" else "run.completed"), "stop_reason": sr})
        elif method == "session/update":
            u = p.get("update") or {}
            k = u.get("sessionUpdate")
            if k == "agent_message_chunk":
                c = u.get("content") or {}
                if c.get("type") == "text":
                    out.append({"kind": "assistant.delta", "text": c.get("text", "")})
            elif k == "tool_call":
                out.append({"kind": "tool.started", "item_id": u.get("toolCallId"), "tool": u.get("kind"),
                            "summary": u.get("title")})
            elif k == "tool_call_update" and u.get("status") in ("completed", "failed"):
                out.append({"kind": "tool.completed", "item_id": u.get("toolCallId"), "status": u.get("status")})
            elif k == "plan":
                out.append({"kind": "progress.plan", "plan": u.get("entries")})
        elif method == "session/request_permission":
            out.append({"kind": "approval.requested", "request_id": m.get("id"),
                        "action": ((p.get("toolCall") or {}).get("title") or "permission"),
                        "options": [o.get("optionId") for o in p.get("options", []) if isinstance(o, dict)],
                        "option_kinds": {o.get("optionId"): o.get("kind") for o in p.get("options", []) if isinstance(o, dict)}})
    return out


def _cmd(c: Any) -> Any:
    if isinstance(c, list):
        return " ".join(str(x) for x in c)[:200]
    return c[:200] if isinstance(c, str) else c


PARSERS = {"codex": codex, "claude_code": claude, "antigravity": agy}
