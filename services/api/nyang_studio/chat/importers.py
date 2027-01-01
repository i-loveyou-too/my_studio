"""Turn existing AI conversations into Studio messages. Pure functions, no model call.

Sources and how sure we are:
- Codex: ``thread/list`` and ``thread/read {threadId, includeTurns: true}`` on app-server.
  Thread/Turn/ThreadItem shapes are pinned to codex-cli 0.174.0-alpha.17's schema
  (docs/evidence/codex-0.174.0-alpha.17-schema). The thread/read params come from the
  schema's own description of ``turns``; the first real read on the Mac confirms them.
- Claude Code: transcript files ``~/.claude/projects/<folder>/<sessionId>.jsonl`` read by
  the Runner only when started with ``--allow-claude-transcripts`` (the user's opt-in).
  Line shape (type user/assistant, message.content as text or blocks) is Claude Code's
  documented transcript; not yet seen on the user's Mac, so unknown lines are skipped.
- Antigravity: ``agy conversations list`` output format is unknown, so Studio shows the
  raw text and offers no per-conversation import (no fake parser).
- Manual (any friend, incl. Muse / Pickle / Dots): pasted text, a ChatGPT data export
  ``conversations.json`` or a claude.ai data export ``conversations.json``.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

CODEX_THREAD_ID = re.compile(r"^[A-Za-z0-9_\-]{1,80}$")
CLAUDE_SESSION_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MAX_IMPORT_MESSAGES = 2000
MAX_TEXT = 50000

Msg = dict[str, Any]  # {"role": "user"|"assistant"|"tool"|"artifact"|"system", "text": str, "data": {...}}


def _ts(v: Any) -> Optional[str]:
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v, tz=timezone.utc).isoformat()
    if isinstance(v, str):
        return v
    return None


def _clip(s: str) -> str:
    return s if len(s) <= MAX_TEXT else s[:MAX_TEXT] + "\n…(잘림)"


# ---------------------------------------------------------------- Codex
def codex_thread_rows(result: dict) -> list[dict]:
    rows = []
    for t in (result or {}).get("data") or []:
        if not isinstance(t, dict) or not CODEX_THREAD_ID.match(str(t.get("id", ""))):
            continue
        rows.append({"ref": t["id"], "title": (t.get("name") or t.get("preview") or "")[:120],
                     "updated_at": _ts(t.get("updatedAt")), "created_at": _ts(t.get("createdAt")),
                     "source": t.get("source"), "model": t.get("model"), "cwd": t.get("cwd")})
    return rows


def _codex_user_text(content: Any) -> str:
    parts = []
    for c in content or []:
        if isinstance(c, dict):
            if c.get("type") == "text":
                parts.append(c.get("text", ""))
            elif c.get("type") in ("localImage", "image"):
                parts.append("[이미지]")
            elif c.get("type") == "mention":
                parts.append(f"@{c.get('name', '')}")
    return "\n".join(p for p in parts if p)


def codex_thread_messages(thread: dict) -> list[Msg]:
    out: list[Msg] = []
    for turn in (thread or {}).get("turns") or []:
        for it in turn.get("items") or []:
            t = it.get("type")
            if t == "userMessage":
                txt = _codex_user_text(it.get("content"))
                if txt:
                    out.append({"role": "user", "text": txt, "data": {"turn_id": turn.get("id")}})
            elif t == "agentMessage" and it.get("text"):
                out.append({"role": "assistant", "text": it["text"], "data": {"turn_id": turn.get("id")}})
            elif t == "commandExecution":
                out.append({"role": "tool", "text": str(it.get("command") or "")[:500],
                            "data": {"phase": "completed", "status": it.get("status"), "exit_code": it.get("exitCode")}})
            elif t == "fileChange":
                files = [c.get("path") for c in it.get("changes") or [] if isinstance(c, dict)]
                out.append({"role": "artifact", "text": "파일 변경: " + ", ".join(f for f in files if f)[:500],
                            "data": {"status": it.get("status")}})
            elif t == "plan" and it.get("text"):
                out.append({"role": "progress", "text": it["text"], "data": {}})
    return out


# ---------------------------------------------------------------- Claude Code transcripts
def _claude_text(content: Any) -> tuple[str, list[str]]:
    if isinstance(content, str):
        return content, []
    texts, tools = [], []
    for b in content or []:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            texts.append(b.get("text", ""))
        elif b.get("type") == "tool_use":
            tools.append(str(b.get("name", "tool")))
        elif b.get("type") == "image":
            texts.append("[이미지]")
    return "\n".join(t for t in texts if t), tools


def claude_transcript_messages(lines: Iterable[Any]) -> list[Msg]:
    out: list[Msg] = []
    for ln in lines:
        if isinstance(ln, str):
            try:
                ln = json.loads(ln)
            except json.JSONDecodeError:
                continue
        if not isinstance(ln, dict) or ln.get("isSidechain") or ln.get("isMeta"):
            continue
        typ, msg = ln.get("type"), ln.get("message") or {}
        if typ not in ("user", "assistant") or not isinstance(msg, dict):
            continue
        text, tools = _claude_text(msg.get("content"))
        if typ == "user" and isinstance(msg.get("content"), list) and not text:
            continue  # tool_result echo lines
        if text:
            out.append({"role": typ, "text": text, "data": {"at": ln.get("timestamp")}})
        for name in tools:
            out.append({"role": "tool", "text": name, "data": {"phase": "started"}})
    return out


def claude_rows(rows: list[dict]) -> list[dict]:
    """Runner-sent listing → rows. Only well-formed session ids pass."""
    return [{"ref": r["session_id"], "title": str(r.get("preview") or "")[:120], "updated_at": r.get("mtime"),
             "folder": r.get("folder"), "size": r.get("size")}
            for r in rows or [] if isinstance(r, dict) and CLAUDE_SESSION_ID.match(str(r.get("session_id", "")))]


# ---------------------------------------------------------------- manual
class ImportFormatError(ValueError):
    pass


def _chatgpt_conv_messages(conv: dict) -> list[Msg]:
    mapping = conv.get("mapping") or {}
    node_id = conv.get("current_node")
    chain = []
    seen = set()
    while node_id and node_id in mapping and node_id not in seen:
        seen.add(node_id)
        chain.append(mapping[node_id])
        node_id = mapping[node_id].get("parent")
    if not chain:  # no current_node: fall back to create_time order
        chain = sorted(mapping.values(), key=lambda n: ((n.get("message") or {}).get("create_time") or 0), reverse=True)
    out = []
    for node in reversed(chain):
        m = node.get("message") or {}
        role = (m.get("author") or {}).get("role")
        parts = (m.get("content") or {}).get("parts") or []
        text = "\n".join(p if isinstance(p, str) else "[첨부]" for p in parts).strip()
        if role in ("user", "assistant") and text:
            out.append({"role": role, "text": text, "data": {"at": _ts(m.get("create_time"))}})
    return out


def _claude_ai_conv_messages(conv: dict) -> list[Msg]:
    out = []
    for m in conv.get("chat_messages") or []:
        role = {"human": "user", "assistant": "assistant"}.get(m.get("sender"))
        text = m.get("text") or ""
        if not text and isinstance(m.get("content"), list):
            text, _ = _claude_text(m["content"])
        if role and text.strip():
            out.append({"role": role, "text": text, "data": {"at": m.get("created_at")}})
    return out


def detect_and_list(fmt: str, content: str) -> list[dict]:
    """Preview: the conversations inside an export file (title + message count)."""
    if fmt == "text":
        return [{"index": 0, "title": (content.strip().splitlines() or [""])[0][:80], "messages": 1}]
    data = _json(content)
    convs = _convs(fmt, data)
    out = []
    for i, c in enumerate(convs):
        msgs = _chatgpt_conv_messages(c) if fmt == "chatgpt_export" else _claude_ai_conv_messages(c)
        out.append({"index": i, "title": str(c.get("title") or c.get("name") or f"대화 {i + 1}")[:120],
                    "messages": len(msgs), "updated_at": _ts(c.get("update_time") or c.get("updated_at"))})
    return out


def manual_messages(fmt: str, content: str, index: int = 0) -> tuple[str, list[Msg]]:
    if fmt == "text":
        text = content.strip()
        if not text:
            raise ImportFormatError("가져올 내용이 비어 있어요")
        return (text.splitlines()[0][:80], [{"role": "system", "text": _clip(text), "data": {"pasted": True}}])
    data = _json(content)
    convs = _convs(fmt, data)
    if not 0 <= index < len(convs):
        raise ImportFormatError("고른 대화가 파일에 없어요")
    c = convs[index]
    msgs = _chatgpt_conv_messages(c) if fmt == "chatgpt_export" else _claude_ai_conv_messages(c)
    if not msgs:
        raise ImportFormatError("이 대화에서 읽을 수 있는 메시지가 없어요")
    return str(c.get("title") or c.get("name") or "가져온 대화")[:120], msgs[:MAX_IMPORT_MESSAGES]


def _json(content: str) -> Any:
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise ImportFormatError(f"JSON을 읽을 수 없어요: {e.msg}") from None


def _convs(fmt: str, data: Any) -> list[dict]:
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not all(isinstance(c, dict) for c in data):
        raise ImportFormatError("내보내기 파일 모양이 아니에요")
    if fmt == "chatgpt_export":
        if data and "mapping" not in data[0]:
            raise ImportFormatError("ChatGPT 내보내기 파일(conversations.json)이 아니에요")
    elif fmt == "claude_export":
        if data and "chat_messages" not in data[0]:
            raise ImportFormatError("claude.ai 내보내기 파일(conversations.json)이 아니에요")
    else:
        raise ImportFormatError("text / chatgpt_export / claude_export 중 하나예요")
    return data
