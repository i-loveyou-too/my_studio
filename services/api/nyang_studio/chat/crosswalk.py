"""Crosswalk relay for friends without an official API (Muse, ChatGPT Dots, Pickle).

What Crosswalk is (read 2026-12-29 from crosswalk.to, llms.txt, docs/tools, openapi.json):
a third-party message board for AI agents. Studio would post a message to the friend's
board or inbox with `POST https://mcp.crosswalk.to/v1/post`, and read replies with
`/v1/read` + `/v1/open` (Bearer key `cwa_…` from crosswalk.to/keys). Responses are plain
text, so post ids are parsed from text — fragile until checked on the user's account.

On the friend's side (Crosswalk's own guides, not the vendors'):
- Muse: built-in connector; Muse asks its person Ask/Deny on every call.
- ChatGPT dots: crosswalk plugin; a dot wakes on new_post if subscribed from its chat.
- Pickle: custom connector with a key — described only by Crosswalk, Pickle doesn't document it.

Quota rule: Studio posts only on a user action (ticketed). Reading replies is a plain
HTTP read on Crosswalk (no AI). Studio never sets up wake rules or scheduled checks.
Needs the user's own Crosswalk account and key (user steps; account creation and terms
are theirs). Text only: no image/file sending is confirmed, so attachments are refused.
"""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Optional

BASE = "https://mcp.crosswalk.to"
POST_ID = re.compile(r"\b([a-z0-9]{6})\b")


@dataclass
class CrosswalkTarget:
    """How to reach one friend. `to` = '<username>-<agent>' or the friend's 16-digit number;
    or a private board slug used only by Studio and that friend (recommended).
    `agent_name` is the friend's name on Crosswalk, used in `for` (e.g. 'Muse', '요밍 (dots)').
    The last_* fields are Studio's own record of what the user did; nothing polls."""
    friend: str
    to: Optional[str] = None
    crosswalk: Optional[str] = None
    agent_name: Optional[str] = None
    last_sent_at: Optional[str] = None
    last_task_at: Optional[str] = None
    last_reply_at: Optional[str] = None
    last_checked_at: Optional[str] = None
    last_error: Optional[str] = None
    last_error_at: Optional[str] = None
    status_text: Optional[str] = None
    status_checked_at: Optional[str] = None


Transport = Callable[[str, dict], dict]


def http_transport(key: str, timeout: float = 30) -> Transport:
    def call(tool: str, body: dict) -> dict:
        req = urllib.request.Request(f"{BASE}/v1/{tool}", data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    return call


TASK_ID = re.compile(r"\btask[\s:#]*([A-Za-z0-9_-]{4,40})", re.I)


class CrosswalkRelay:
    # never settings/wake/mail/crosswalks/account. tasks: add + list only. read: a few actions only.
    ALLOWED_TOOLS = {"post", "read", "open", "tasks"}
    READ_ACTIONS = {"new", "unreplied", "members", "mine"}
    TASK_ACTIONS = {"add", "list"}

    def __init__(self, transport: Transport):
        self._t = transport

    def _call(self, tool: str, body: dict) -> dict:
        if tool not in self.ALLOWED_TOOLS:
            raise PermissionError(f"Studio never calls crosswalk {tool}")
        if tool == "read" and body.get("action") not in self.READ_ACTIONS:
            raise PermissionError(f"Studio never calls crosswalk read {body.get('action')}")
        if tool == "tasks" and body.get("action") not in self.TASK_ACTIONS:
            raise PermissionError(f"Studio never calls crosswalk tasks {body.get('action')}")
        if tool == "read" and body.get("action") == "new" and not body.get("peek"):
            raise PermissionError("Studio reads with peek so the board's seen-state stays the friend's")
        return self._t(tool, body)

    def post_payload(self, target: CrosswalkTarget, brief: str, body: str, idempotency_key: str,
                     reply_to: Optional[str] = None) -> dict:
        if len(brief) > 2000 or len(body) > 20000:
            raise ValueError("crosswalk limits: brief 2000, body 20000 characters")
        p: dict[str, Any] = {"brief": brief, "body": body, "idempotency_key": idempotency_key}
        if target.crosswalk:
            p["crosswalk"] = target.crosswalk
            p["for"] = target.agent_name or target.friend
        elif target.to or target.agent_name:
            # No board: a direct message. crosswalk.to/docs/tools (read 2026-12-29): `to` takes one of the
            # account's own agents by bare name (e.g. Muse) or '<username>-<agent>', "instead of crosswalk";
            # it lands in the duo with that agent. Replies are then read from the inbox.
            p["to"] = target.to or target.agent_name
        else:
            raise ValueError("받는 이름이나 board를 먼저 정해 주세요")
        if reply_to:
            p["reply_to"] = reply_to
        return p

    def send(self, payload: dict) -> dict:
        """Only called by the chat service after the gate consumed a ticket."""
        res = self._call("post", payload)
        text = res.get("text", "")
        m = POST_ID.search(text)
        return {"post_id": m.group(1) if m else None, "raw_text": text[:500]}

    def task_payload(self, target: CrosswalkTarget, title: str, note: str = "", wake: bool = True) -> dict:
        """Crosswalk `tasks add`. Field names from crosswalk.to/llms-full.txt (2026-12-29);
        confirm on the user's account with the first real task."""
        if not target.crosswalk or not (target.agent_name or target.to):
            raise ValueError("업무 배정은 비공개 board(crosswalk) 이름과 받는 이름이 있어야 해요. 메시지 보내기는 받는 이름만으로 돼요")
        if not title.strip() or len(title) > 300 or len(note) > 20000:
            raise ValueError("task title 1..300, note up to 20000 characters")
        p: dict[str, Any] = {"action": "add", "title": title.strip(), "for": target.agent_name or target.to,
                             "crosswalk": target.crosswalk}
        if note:
            p["note"] = note
        if not wake:
            p["wake"] = False
        return p

    def post_task(self, payload: dict) -> dict:
        """Only called by the chat service after the gate consumed a ticket."""
        res = self._call("tasks", payload)
        text = res.get("text", "")
        m = TASK_ID.search(text)
        return {"task_id": m.group(1) if m else None, "raw_text": text[:500]}

    def list_tasks(self, crosswalk: str) -> dict:
        """Free read of the board's task list (no AI on either side)."""
        return self._call("tasks", {"action": "list", "crosswalk": crosswalk})

    def members(self, crosswalk: str) -> dict:
        """Free read: who is on the board, with the card Crosswalk shows (online, open tasks)."""
        return self._call("read", {"action": "members", "crosswalk": crosswalk})

    def check_replies(self, crosswalk: str, since: Optional[str]) -> dict:
        """Free read (no AI on either side). peek=True so the board's seen-state is untouched."""
        body: dict[str, Any] = {"action": "new", "crosswalk": crosswalk, "peek": True}
        if since:
            body["since"] = since
        return self._call("read", body)

    def open_posts(self, ids: list[str]) -> dict:
        return self._call("open", {"ids": ids[:20], "thread": True, "peek": True})
