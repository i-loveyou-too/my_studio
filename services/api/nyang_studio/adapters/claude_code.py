"""Claude Code (하치와레) via official hooks, statusline JSON and print-mode stream-json.

Docs: https://code.claude.com/docs/en/hooks , /statusline , /cli-reference
Only metadata is kept: prompts, tool inputs, tool outputs and transcripts are dropped.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from ..domain.models import (
    AuthMode,
    BillingMode,
    Capability as C,
    CapabilityEntry,
    ContextSample,
    EventType as E,
    ProviderDescriptor,
    ProviderKind,
    Quality,
    QuotaWindow,
    SupportLevel as L,
    ToolCategory,
    Verification as V,
)
from ..domain.quota import pct_or_none, remaining_from_used
from ._common import looks_like_test, mk_event
from ..policy import require_user_task
from .base import CommandSpec, NormalizeContext, NormalizeResult, ProbeStep, ProviderAdapter, epoch_to_dt

SRC_HOOK = "claude-code-hook"
SRC_STATUS = "claude-code-statusline"
SRC_STREAM = "claude-code-stream-json"
DOC_HOOKS = "https://code.claude.com/docs/en/hooks"
DOC_STATUS = "https://code.claude.com/docs/en/statusline"
DOC_CLI = "https://code.claude.com/docs/en/cli-reference"

TOOL_CAT = {
    "Edit": ToolCategory.EDIT, "Write": ToolCategory.EDIT, "MultiEdit": ToolCategory.EDIT,
    "NotebookEdit": ToolCategory.EDIT,
    "Read": ToolCategory.READ, "Glob": ToolCategory.SEARCH, "Grep": ToolCategory.SEARCH, "LS": ToolCategory.READ,
    "WebFetch": ToolCategory.WEB, "WebSearch": ToolCategory.WEB,
    "Bash": ToolCategory.SHELL,
}

AUTH_MAP = {
    "claude.ai": (AuthMode.SUBSCRIPTION_LOGIN, BillingMode.SUBSCRIPTION),
    "oauth_token": (AuthMode.OAUTH_TOKEN, BillingMode.UNKNOWN),
    "api_key": (AuthMode.API_KEY, BillingMode.API_METERED),
    "api_key_helper": (AuthMode.API_KEY, BillingMode.API_METERED),
    "third_party": (AuthMode.THIRD_PARTY, BillingMode.UNKNOWN),
    "none": (AuthMode.NONE, BillingMode.UNKNOWN),
}

RATE_WINDOWS = {"five_hour": 300, "seven_day": 10080}


def tool_category(tool_name: str | None, tool_input: Any) -> ToolCategory:
    if tool_name == "Bash" and isinstance(tool_input, dict) and looks_like_test(tool_input.get("command")):
        return ToolCategory.TEST
    if tool_name and tool_name.startswith("mcp__"):
        return ToolCategory.OTHER
    return TOOL_CAT.get(tool_name or "", ToolCategory.OTHER)


class ClaudeCodeAdapter(ProviderAdapter):
    kind = ProviderKind.CLAUDE_CODE

    def descriptor(self) -> ProviderDescriptor:
        def ce(cap, lvl, via, doc, conf="H", notes="", ver=V.FIXTURE_TESTED):
            return CapabilityEntry(capability=cap, level=lvl, verification=ver, via=via,
                                   notes=notes, doc_url=doc, doc_observed_at="2026-12-29", confidence=conf)
        return ProviderDescriptor(
            kind=self.kind, display_name="Claude Code", friend_names=["하치와레"],
            adapter_version=self.adapter_version, integration="local_cli",
            capabilities=[
                ce(C.OBSERVE, L.SUPPORTED, "hooks (http → localhost runner) + claude agents --json (session list)", DOC_HOOKS,
                   notes="session list read on the user's Mac 2026-12-29 (2.1.358). Live hook events not yet seen; "
                         "user-started terminal sessions need a hook in ~/.claude/settings.json (consent + backup)",
                   ver=V.DEVICE_VERIFIED),
                ce(C.DISPATCH, L.SUPPORTED, "claude -p --output-format stream-json --verbose", DOC_CLI),
                ce(C.APPROVE, L.PARTIAL, "PermissionRequest hook / print-mode permission handling", DOC_HOOKS, conf="M",
                   notes="terminal sessions: observe only, user answers in the terminal"),
                ce(C.CANCEL, L.PARTIAL, "signal to Studio-spawned process only", DOC_CLI),
                ce(C.RESUME, L.SUPPORTED, "claude -r <session>", DOC_CLI),
                ce(C.QUOTA, L.PARTIAL, "statusline rate_limits.five_hour/seven_day", DOC_STATUS,
                   notes="account is claude.ai Pro (auth status, 2026-12-29) so the fields should appear after the "
                         "first API response; not yet observed. No read-only command for limits"),
                ce(C.CONTEXT, L.SUPPORTED, "statusline context_window", DOC_STATUS,
                   notes="used_percentage is of the auto-compact window since v2.1.336"),
                ce(C.IMPORT, L.SUPPORTED, "transcript_path (off by default)", DOC_HOOKS),
                ce(C.DEEP_LINK, L.UNKNOWN, "claude --desktop -r opens Desktop app", DOC_CLI, conf="M"),
            ],
        )

    def probe_plan(self) -> list[ProbeStep]:
        return [
            ProbeStep("claude.version", ["claude", "--version"], "installed version"),
            ProbeStep("claude.auth", ["claude", "auth", "status"], "authMethod → billing mode (no secret printed)",
                      expect='{"authMethod": "claude.ai", ...}'),
            ProbeStep("claude.agents", ["claude", "agents", "--json"], "active background sessions"),
            ProbeStep("claude.doctor", ["claude", "doctor"], "settings validation, read-only"),
        ]

    # ------------------------------------------------------------ helpers
    @staticmethod
    def hook_settings(runner_url: str, token_env: str = "NYANG_HOOK_TOKEN") -> dict[str, Any]:
        """Settings JSON for ``claude --settings`` (session-scoped; user files untouched)."""
        events = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
                  "PermissionRequest", "PermissionDenied", "Notification", "SubagentStart", "SubagentStop",
                  "Stop", "StopFailure", "Interrupt", "PreCompact", "PostCompact", "SessionEnd"]
        handler = {"type": "http", "url": runner_url, "timeout": 5,
                   "headers": {"X-Nyang-Token": f"${token_env}"}, "allowedEnvVars": [token_env]}
        return {"hooks": {ev: [{"hooks": [handler]}] for ev in events}}

    @staticmethod
    def auth_from_status(status_json: dict[str, Any]) -> tuple[AuthMode, BillingMode]:
        return AUTH_MAP.get(status_json.get("authMethod", ""), (AuthMode.UNKNOWN, BillingMode.UNKNOWN))

    def build_dispatch(self, *, prompt: str, cwd: str, user_task_id: Optional[str] = None, permission_mode: str = "default",
                       max_turns: int = 30, max_budget_usd: float | None = None,
                       hook_settings: dict | None = None, session_id: str | None = None, **kw: Any) -> CommandSpec:
        require_user_task(user_task_id)  # user rule: spend quota only on user-issued tasks
        if permission_mode in ("bypassPermissions",):
            raise ValueError("Studio never dispatches with bypassPermissions")
        argv = ["claude", "-p", "--output-format", "stream-json", "--verbose",
                "--permission-mode", permission_mode, "--max-turns", str(max_turns)]
        if max_budget_usd is not None:
            argv += ["--max-budget-usd", str(max_budget_usd)]
        if hook_settings:
            argv += ["--settings", json.dumps(hook_settings, separators=(",", ":"))]
        if session_id:
            argv += ["--session-id", session_id]
        argv += ["--", prompt]
        return CommandSpec(argv=argv, notes=f"cwd={cwd}; run as argv, never through a shell")

    # ------------------------------------------------------------ normalize
    def normalize(self, raw: Any, ctx: NormalizeContext) -> NormalizeResult:
        items = raw if isinstance(raw, list) else [raw]
        res = NormalizeResult()
        for i, it in enumerate(items):
            if "hook_event_name" in it:
                res.extend(self._hook(it, ctx, i))
            elif "context_window" in it or "rate_limits" in it:
                res.extend(self._statusline(it, ctx))
            elif "authMethod" in it:
                res.account_meta.update(self.account_meta_from_status(it))
            elif "sessionId" in it and "kind" in it and "pid" in it:
                res.extend(self._agent_row(it, ctx))
            elif it.get("type") in ("system", "assistant", "user", "result"):
                res.extend(self._stream(it, ctx, i))
            else:
                res.warnings.append("claude_code: unrecognized payload shape")
        return res

    @classmethod
    def account_meta_from_status(cls, st: dict[str, Any]) -> dict[str, Any]:
        """From `claude auth status`. Keeps only auth method and plan; email/org ids are ignored."""
        mode, billing = cls.auth_from_status(st)
        meta: dict[str, Any] = {"auth_mode": mode.value, "billing_mode": billing.value}
        plan = st.get("subscriptionType") or st.get("planTier")
        if isinstance(plan, str):
            meta["plan_label"] = plan
        return meta

    AGENT_STATUS = {"idle": "IDLE", "running": "ACTIVE", "working": "ACTIVE", "busy": "ACTIVE",
                    "waiting": "WAITING_INPUT", "needs_input": "WAITING_INPUT"}

    def _agent_row(self, a: dict[str, Any], ctx: NormalizeContext) -> NormalizeResult:
        """One row of `claude agents --json` (pinned 2.1.358: pid, cwd, kind, startedAt, sessionId, name, status).
        Only "idle" has been observed; other status words map conservatively. pid/name/cwd are not kept."""
        r = NormalizeResult()
        sid = str(a["sessionId"])
        r.sessions_seen[sid] = {"cwd_label": _label(a.get("cwd")) if not str(a.get("cwd", "")).startswith("<redacted") else None,
                                "last_activity_at": epoch_to_dt(a.get("startedAt"))}
        state = self.AGENT_STATUS.get(str(a.get("status", "")).lower(), "UNKNOWN")
        r.events.append(mk_event(self.kind, "claude-code-agents", ctx, E.SESSION_DISCOVERED, sid,
                                 {"initial_state": state, "kind": a.get("kind"), "agent_status": a.get("status")}))
        return r

    def _hook(self, h: dict[str, Any], ctx: NormalizeContext, seq: int) -> NormalizeResult:
        r = NormalizeResult()
        ev = h["hook_event_name"]
        sid = h.get("session_id")
        if sid:
            r.sessions_seen[sid] = {"model_id": h.get("model"), "cwd_label": _label(h.get("cwd")),
                                    "permission_mode": h.get("permission_mode")}
        tname = h.get("tool_name")
        tid = h.get("tool_use_id")
        mk = lambda et, payload=None: mk_event(self.kind, SRC_HOOK, ctx, et, sid, payload)  # noqa: E731
        if ev == "SessionStart":
            r.events.append(mk(E.SESSION_STARTED, {"source": h.get("source")}))
        elif ev == "UserPromptSubmit":
            r.events.append(mk(E.TURN_STARTED))  # prompt text dropped
        elif ev == "PreToolUse":
            if tname in ("Task", "Agent"):
                r.events.append(mk(E.SUBAGENT_LINKED, {"tool_use_id": tid}))
            r.events.append(mk(E.TOOL_STARTED, {"tool_category": tool_category(tname, h.get("tool_input")).value,
                                                 "tool_name": tname, "tool_use_id": tid}))
        elif ev in ("PostToolUse", "PostToolUseFailure"):
            r.events.append(mk(E.TOOL_COMPLETED, {"tool_use_id": tid, "tool_name": tname,
                                                   "status": "failed" if ev.endswith("Failure") else "completed"}))
        elif ev == "PermissionRequest":
            r.events.append(mk(E.APPROVAL_REQUESTED, {"tool_name": tname, "tool_use_id": tid,
                                                       "answerable": False}))
        elif ev == "PermissionDenied":
            r.events.append(mk(E.APPROVAL_RESOLVED, {"decision": "deny", "tool_use_id": tid}))
        elif ev == "Notification":
            nt = h.get("notification_type") or h.get("matcher") or h.get("type")
            if nt == "permission_prompt":
                r.events.append(mk(E.APPROVAL_REQUESTED, {"answerable": False}))
            elif nt == "idle_prompt":
                r.events.append(mk(E.INPUT_REQUESTED))
        elif ev in ("Stop", "SubagentStop"):
            if ev == "Stop":
                r.events.append(mk(E.TURN_COMPLETED, {"status": "completed"}))
        elif ev == "StopFailure":
            r.events.append(mk(E.TURN_COMPLETED, {"status": "failed"}))
        elif ev == "Interrupt":
            r.events.append(mk(E.TURN_INTERRUPTED))
        elif ev in ("PreCompact", "PostCompact"):
            r.events.append(mk(E.CONTEXT_UPDATED, {"compaction": ev, "trigger": h.get("trigger")}))
        elif ev == "SessionEnd":
            r.events.append(mk(E.SESSION_ENDED, {"reason": h.get("reason")}))
        cw = h.get("context_window") or {}
        if sid and cw.get("context_window_size") and sid not in r.contexts:
            pass  # window size alone is not a usage sample; statusline supplies usage
        return r

    def _statusline(self, s: dict[str, Any], ctx: NormalizeContext) -> NormalizeResult:
        r = NormalizeResult()
        sid = s.get("session_id")
        cw = s.get("context_window") or {}
        if sid and cw:
            used = cw.get("total_input_tokens")
            size = cw.get("context_window_size")
            pct = pct_or_none(cw.get("used_percentage"))
            cu = cw.get("current_usage") or {}
            has_usage = isinstance(used, int) and used > 0
            r.contexts[sid] = ContextSample(
                used_tokens=used if has_usage else None, window_tokens=size,
                used_pct=pct, basis="auto_compact_window" if pct is not None else "unknown",
                input_tokens=cu.get("input_tokens"), output_tokens=cu.get("output_tokens"),
                cached_tokens=cu.get("cache_read_input_tokens"),
                observed_at=ctx.observed_at, source=SRC_STATUS,
                quality=Quality.VERIFIED if (pct is not None or has_usage) else Quality.UNAVAILABLE,
            )
            r.sessions_seen[sid] = {"model_id": (s.get("model") or {}).get("id"),
                                    "cwd_label": _label((s.get("workspace") or {}).get("current_dir"))}
        rl = s.get("rate_limits")
        if isinstance(rl, dict):
            for bucket, mins in RATE_WINDOWS.items():
                w = rl.get(bucket)
                if not isinstance(w, dict):
                    continue
                used = pct_or_none(w.get("used_percentage"))
                r.quotas.append(QuotaWindow(
                    provider=self.kind, provider_account_id=ctx.provider_account_id,
                    model_group="claude", bucket_id=bucket, window_minutes=mins, unit="percent",
                    used_pct=used, remaining_pct=remaining_from_used(used),
                    resets_at=epoch_to_dt(w.get("resets_at")), observed_at=ctx.observed_at,
                    source=f"{SRC_STATUS}:rate_limits",
                    quality=Quality.VERIFIED if used is not None else Quality.UNAVAILABLE,
                    error_code=None if used is not None else "missing_or_out_of_range", origin=ctx.origin))
            # spend_limit (gateway) is USD and an estimate; stored as its own unit, never as KRW billed.
            sp = rl.get("spend_limit")
            if isinstance(sp, dict):
                used = pct_or_none(sp.get("used_percentage"))
                r.quotas.append(QuotaWindow(
                    provider=self.kind, provider_account_id=ctx.provider_account_id,
                    model_group="claude", bucket_id="spend_limit", label=sp.get("period"), unit="percent",
                    used_pct=used, remaining_pct=remaining_from_used(used),
                    resets_at=epoch_to_dt(sp.get("resets_at")), observed_at=ctx.observed_at,
                    source=f"{SRC_STATUS}:spend_limit(estimate)",
                    quality=Quality.DERIVED if used is not None else Quality.UNAVAILABLE, origin=ctx.origin))
        # NOTE: rate_limits absent => we emit nothing; the API reports these windows as unavailable.
        return r

    def _stream(self, m: dict[str, Any], ctx: NormalizeContext, seq: int) -> NormalizeResult:
        r = NormalizeResult()
        sid = m.get("session_id")
        t = m.get("type")
        if t == "system" and m.get("subtype") == "init":
            r.sessions_seen[sid] = {"model_id": m.get("model"), "studio_owned": True}
            r.events.append(mk_event(self.kind, SRC_STREAM, ctx, E.SESSION_STARTED, sid))
            r.events.append(mk_event(self.kind, SRC_STREAM, ctx, E.TURN_STARTED, sid))
        elif t == "assistant":
            for block in (m.get("message") or {}).get("content", []) or []:
                if block.get("type") == "tool_use":
                    r.events.append(mk_event(self.kind, SRC_STREAM, ctx, E.TOOL_STARTED, sid, {
                        "tool_category": tool_category(block.get("name"), block.get("input")).value,
                        "tool_name": block.get("name"), "tool_use_id": block.get("id")}))
        elif t == "user":
            for block in (m.get("message") or {}).get("content", []) or []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    r.events.append(mk_event(self.kind, SRC_STREAM, ctx, E.TOOL_COMPLETED, sid,
                                             {"tool_use_id": block.get("tool_use_id"),
                                              "status": "failed" if block.get("is_error") else "completed"}))
        elif t == "result":
            failed = bool(m.get("is_error")) or (m.get("subtype") not in (None, "success"))
            r.events.append(mk_event(self.kind, SRC_STREAM, ctx, E.TURN_COMPLETED, sid, {
                "status": "failed" if failed else "completed",
                "subtype": m.get("subtype"),
                "num_turns": m.get("num_turns"),
                "cost_estimate_usd": m.get("total_cost_usd"),  # estimate, not billed
            }))
        return r


def _label(cwd: Any) -> Any:
    if not isinstance(cwd, str) or not cwd:
        return None
    return cwd.rstrip("/").split("/")[-1]
