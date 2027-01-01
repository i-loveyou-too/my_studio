"""Turn provider output for a Studio-owned chat into ChatEvents (text is kept here,
unlike the observe adapters, because the user is reading this conversation).

ChatEvent kinds: session.bound, assistant.delta, assistant.message, tool.started,
tool.completed, approval.requested, progress.plan, artifact.diff, run.completed,
run.failed, run.interrupted, turn.started.
"""
from __future__ import annotations

from typing import Any, Iterable

ChatEvent = dict[str, Any]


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
            st = (p.get("turn") or {}).get("status")
            out.append({"kind": {"interrupted": "run.interrupted", "failed": "run.failed"}.get(st, "run.completed")})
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
        elif t == "result":
            ok = not m.get("is_error") and m.get("subtype") in (None, "success")
            out.append({"kind": "run.completed" if ok else "run.failed",
                        "cost_estimate_usd": m.get("total_cost_usd"), "denied": m.get("permission_denials")})
    return out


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
