"""Google Antigravity CLI (우사기): ``agy usage --json`` for quota, ``agy acp`` for sessions.

Docs: https://antigravity.google/docs/cli/commands/usage/ , https://antigravity.google/docs/cli/reference/
The JSON of ``agy usage --json`` is not documented. Its real shape was captured on the
user's Mac on 2026-12-29 (agy 1.6.5): a print-mode envelope
``{status, response (TSV text), num_turns: 0, usage, command: {data: {groups: [{name,
description, buckets: [{id, name, window, remaining_fraction, reset_time?}]}]}}}``.
That shape is parsed as ``verified``. Older guessed shapes are still accepted but
marked ``derived``/``schema_unpinned``. Model groups are kept verbatim.
"""
from __future__ import annotations

from typing import Any, Optional

from ..domain.models import (
    Capability as C,
    CapabilityEntry,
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
from ._common import mk_event
from ..policy import require_user_task
from .base import CommandSpec, NormalizeContext, NormalizeResult, ProbeStep, ProviderAdapter, epoch_to_dt

SRC_USAGE = "agy-usage-json"
SRC_ACP = "agy-acp"
DOC_USAGE = "https://antigravity.google/docs/cli/commands/usage/"
DOC_CLI = "https://antigravity.google/docs/cli/reference/"

ACP_KIND = {
    "read": ToolCategory.READ, "search": ToolCategory.SEARCH, "fetch": ToolCategory.WEB,
    "edit": ToolCategory.EDIT, "delete": ToolCategory.EDIT, "move": ToolCategory.EDIT,
    "execute": ToolCategory.SHELL, "think": ToolCategory.OTHER, "other": ToolCategory.OTHER,
}

GROUP_KEYS = ("model_group", "modelGroup", "group", "model_family", "modelFamily", "model", "name")
LIMIT_KEYS = ("limit", "limit_name", "limitName", "window", "period", "bucket")
REMAIN_PCT_KEYS = ("remaining_percent", "remainingPercent", "remaining_pct", "percent_remaining")
USED_PCT_KEYS = ("used_percent", "usedPercent", "used_pct", "percent_used")
FRACTION_KEYS = ("remaining_fraction", "remainingFraction")
REMAIN_COUNT_KEYS = ("remaining", "remaining_count", "remainingCount")
LIMIT_COUNT_KEYS = ("limit_count", "limitCount", "total", "max")
RESET_KEYS = ("resets_at", "resetsAt", "reset_at", "resetAt", "reset_time", "resetTime")


def _first(d: dict, keys) -> Any:
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


class AntigravityAdapter(ProviderAdapter):
    kind = ProviderKind.ANTIGRAVITY

    def descriptor(self) -> ProviderDescriptor:
        def ce(cap, lvl, via, doc=DOC_CLI, conf="H", notes="", ver=V.FIXTURE_TESTED):
            return CapabilityEntry(capability=cap, level=lvl, verification=ver, via=via, notes=notes,
                                   doc_url=doc, doc_observed_at="2026-12-29", confidence=conf)
        return ProviderDescriptor(
            kind=self.kind, display_name="Google Antigravity", friend_names=["우사기"],
            adapter_version=self.adapter_version, integration="local_cli",
            capabilities=[
                ce(C.OBSERVE, L.PARTIAL, "agy acp session/update (Studio-owned sessions)", conf="M",
                   notes="observing sessions already open in the IDE/GUI is unverified"),
                ce(C.DISPATCH, L.SUPPORTED, "agy acp session/prompt or agy -p --output-format stream-json"),
                ce(C.APPROVE, L.PARTIAL, "ACP session/request_permission", conf="M"),
                ce(C.CANCEL, L.PARTIAL, "ACP session/cancel", conf="M"),
                ce(C.RESUME, L.SUPPORTED, "--conversation <id> / -c"),
                ce(C.QUOTA, L.SUPPORTED, "agy usage --json (command.data.groups[].buckets[])", DOC_USAGE,
                   notes="read on the user's Mac 2026-12-29, agy 1.6.5, Google OAuth, num_turns 0; "
                         "unavailable with Gemini API key sign-in", ver=V.DEVICE_VERIFIED),
                ce(C.CONTEXT, L.UNKNOWN, "not documented", conf="L", ver=V.DOC_ONLY),
                ce(C.IMPORT, L.PARTIAL, "agy conversations list", conf="M", ver=V.DOC_ONLY),
                ce(C.DEEP_LINK, L.UNKNOWN, "none documented", conf="L", ver=V.DOC_ONLY),
            ],
        )

    def probe_plan(self) -> list[ProbeStep]:
        return [
            ProbeStep("agy.version", ["agy", "--version"], "installed version"),
            ProbeStep("agy.login", ["agy", "login", "--status"], "signed-in check (exit 0/1)"),
            ProbeStep("agy.usage", ["agy", "usage", "--json"], "raw quota JSON → save schema snapshot",
                      expect="one row per quota limit"),
            ProbeStep("agy.help.acp", ["agy", "acp", "--help"], "ACP flags for this version"),
            ProbeStep("agy.conversations", ["agy", "conversations", "list"], "output format check"),
        ]

    def build_dispatch(self, *, prompt: str, cwd: str, user_task_id: Optional[str] = None, mode: str = "plan", **kw: Any) -> CommandSpec:
        require_user_task(user_task_id)  # user rule: spend quota only on user-issued tasks
        if mode not in ("plan", "accept-edits", "auto"):
            raise ValueError("unknown mode")
        return CommandSpec(argv=["agy", "-p", prompt, "--output-format", "stream-json", "--mode", mode],
                           notes=f"cwd={cwd}; never --dangerously-skip-permissions")

    # ------------------------------------------------------------ normalize
    def normalize(self, raw: Any, ctx: NormalizeContext) -> NormalizeResult:
        if isinstance(raw, dict) and raw.get("jsonrpc"):
            return self._acp([raw], ctx)
        if isinstance(raw, list) and raw and isinstance(raw[0], dict) and raw[0].get("jsonrpc"):
            return self._acp(raw, ctx)
        return self._usage(raw, ctx)

    def _rows(self, raw: Any) -> list[dict]:
        if isinstance(raw, list):
            return [r for r in raw if isinstance(r, dict)]
        if isinstance(raw, dict):
            for k in ("quotas", "limits", "usage", "rows", "models", "modelGroups", "model_groups"):
                v = raw.get(k)
                if isinstance(v, list):
                    return [r for r in v if isinstance(r, dict)]
                if isinstance(v, dict):  # {"Gemini": {...}, "Claude": {...}}
                    return [{"model_group": g, **row} for g, row in v.items() if isinstance(row, dict)]
        return []

    WINDOW_MIN = {"5h": 300, "weekly": 10080, "daily": 1440}

    def _pinned(self, raw: dict, ctx: NormalizeContext) -> Optional[NormalizeResult]:
        groups = ((raw.get("command") or {}).get("data") or {}).get("groups")
        if not isinstance(groups, list):
            return None
        r = NormalizeResult()
        tsv_names = _tsv_group_names(raw.get("response"))
        for gi, g in enumerate(groups):
            if not isinstance(g, dict):
                continue
            gname = g.get("name") if isinstance(g.get("name"), str) and not g["name"].startswith("<redacted") else None
            for b in g.get("buckets") or []:
                if not isinstance(b, dict):
                    continue
                bid = str(b.get("id") or f"g{gi}")
                group = gname or (tsv_names[gi] if gi < len(tsv_names) else bid.split("-")[0])
                frac = b.get("remaining_fraction")
                rem = round(frac * 100, 4) if isinstance(frac, (int, float)) and not isinstance(frac, bool) and 0 <= frac <= 1 else None
                win = b.get("window")
                bname = b.get("name") if isinstance(b.get("name"), str) and not b["name"].startswith("<redacted") else None
                r.quotas.append(QuotaWindow(
                    provider=self.kind, provider_account_id=ctx.provider_account_id,
                    model_group=str(group), bucket_id=bid, label=bname or (str(win) if win else None),
                    window_minutes=self.WINDOW_MIN.get(str(win)), unit="percent" if rem is not None else "unknown",
                    used_pct=remaining_from_used(rem), remaining_pct=rem,
                    resets_at=epoch_to_dt(b.get("reset_time")), observed_at=ctx.observed_at,
                    source=f"{SRC_USAGE}:command.data.groups",
                    quality=Quality.VERIFIED if rem is not None else Quality.UNAVAILABLE,
                    error_code=None if rem is not None else "no_remaining_fraction", origin=ctx.origin))
        if raw.get("num_turns") not in (0, None):
            r.warnings.append("agy usage reported model turns > 0")
        return r

    def _usage(self, raw: Any, ctx: NormalizeContext) -> NormalizeResult:
        if isinstance(raw, dict):
            pinned = self._pinned(raw, ctx)
            if pinned is not None:
                return pinned
        r = NormalizeResult()
        if isinstance(raw, dict) and (raw.get("error") or raw.get("unavailable")):
            r.warnings.append("agy usage unavailable: " + str(raw.get("error") or raw.get("unavailable"))[:120])
            return r
        rows = self._rows(raw)
        if not rows:
            r.warnings.append("agy usage: no rows recognized (schema unpinned)")
        for i, row in enumerate(rows):
            group = _first(row, GROUP_KEYS)
            if group is None:
                r.warnings.append(f"agy usage row {i}: no model group key")
                continue
            bucket = str(_first(row, LIMIT_KEYS) or f"limit{i}")
            remaining_pct: Optional[float] = pct_or_none(_first(row, REMAIN_PCT_KEYS))
            used_pct: Optional[float] = pct_or_none(_first(row, USED_PCT_KEYS))
            frac = _first(row, FRACTION_KEYS)
            if remaining_pct is None and isinstance(frac, (int, float)) and 0 <= frac <= 1:
                remaining_pct = round(frac * 100, 4)
            if remaining_pct is None and used_pct is not None:
                remaining_pct = remaining_from_used(used_pct)
            if used_pct is None and remaining_pct is not None:
                used_pct = remaining_from_used(remaining_pct)
            rc = _first(row, REMAIN_COUNT_KEYS)
            remaining_count = float(rc) if isinstance(rc, (int, float)) and not isinstance(rc, bool) and remaining_pct is None else None
            lc = _first(row, LIMIT_COUNT_KEYS)
            limit_count = float(lc) if isinstance(lc, (int, float)) and not isinstance(lc, bool) else None
            has = remaining_pct is not None or remaining_count is not None
            unit = "percent" if remaining_pct is not None else ("count" if remaining_count is not None else "unknown")
            r.quotas.append(QuotaWindow(
                provider=self.kind, provider_account_id=ctx.provider_account_id,
                model_group=str(group), bucket_id=bucket, label=str(_first(row, LIMIT_KEYS) or "") or None,
                unit=unit, used_pct=used_pct if has else None, remaining_pct=remaining_pct,
                remaining_count=remaining_count, limit_count=limit_count,
                resets_at=epoch_to_dt(_first(row, RESET_KEYS)), observed_at=ctx.observed_at,
                source=f"{SRC_USAGE}:schema_unpinned",
                quality=Quality.DERIVED if has else Quality.UNAVAILABLE,
                error_code=None if has else "no_remaining_value", origin=ctx.origin))
        return r

    def _acp(self, msgs: list[dict], ctx: NormalizeContext) -> NormalizeResult:
        r = NormalizeResult()
        for seq, m in enumerate(msgs):
            method = m.get("method")
            p = m.get("params") or {}
            sid = p.get("sessionId")
            res = m.get("result")
            if method is None and isinstance(res, dict):
                if "sessionId" in res:
                    r.sessions_seen[res["sessionId"]] = {"studio_owned": True}
                    r.events.append(mk_event(self.kind, SRC_ACP, ctx, E.SESSION_STARTED, res["sessionId"]))
                if "stopReason" in res:
                    sr = res["stopReason"]
                    sid2 = res.get("sessionId") or m.get("_sessionId")
                    et = E.TURN_INTERRUPTED if sr == "cancelled" else E.TURN_COMPLETED
                    r.events.append(mk_event(self.kind, SRC_ACP, ctx, et, sid2,
                                             {"status": "failed" if sr == "refusal" else "completed",
                                              "stop_reason": sr}))
                continue
            if method == "session/prompt":
                r.events.append(mk_event(self.kind, SRC_ACP, ctx, E.TURN_STARTED, sid))
            elif method == "session/update":
                u = p.get("update") or {}
                kind = u.get("sessionUpdate")
                if kind == "tool_call":
                    cat = ACP_KIND.get(u.get("kind", "other"), ToolCategory.OTHER)
                    r.events.append(mk_event(self.kind, SRC_ACP, ctx, E.TOOL_STARTED, sid,
                                             {"tool_category": cat.value, "item_id": u.get("toolCallId")}))
                elif kind == "tool_call_update" and u.get("status") in ("completed", "failed"):
                    r.events.append(mk_event(self.kind, SRC_ACP, ctx, E.TOOL_COMPLETED, sid,
                                             {"item_id": u.get("toolCallId"), "status": u.get("status")}))
            elif method == "session/request_permission":
                tc = p.get("toolCall") or {}
                r.events.append(mk_event(self.kind, SRC_ACP, ctx, E.APPROVAL_REQUESTED, sid, {
                    "request_id": m.get("id"), "item_id": tc.get("toolCallId"),
                    "option_kinds": [o.get("kind") for o in p.get("options", []) if isinstance(o, dict)],
                    "answerable": True}))
        return r


def _tsv_group_names(text: Any) -> list[str]:
    """Group names in first-seen order from the TSV ``response`` text (one row per bucket)."""
    names: list[str] = []
    if isinstance(text, str):
        for line in text.splitlines():
            cell = line.split("\t")[0].strip()
            if cell and cell not in names:
                names.append(cell)
    return names
