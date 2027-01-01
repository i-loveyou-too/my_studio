"""Codex (치이카와) via the official ``codex app-server`` JSON-RPC protocol.

Docs: https://learn.chatgpt.com/docs/app-server ,
      https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md
Field names for rate limits / token usage are confidence M until the Mac run of
``codex app-server generate-json-schema`` pins them (MAC_HANDOFF step 2).
"""
from __future__ import annotations

from typing import Any, Optional

from ..domain.models import (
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

SRC = "codex-app-server"
DOC = "https://learn.chatgpt.com/docs/app-server"
DOC_AT = "2026-12-29T03:25Z"
# Field names below are pinned to the schema generated on the user's Mac on 2026-12-29
# (codex-cli 0.174.0-alpha.17, `codex app-server generate-json-schema`). See
# docs/evidence/2026-12-29-codex.md. Re-check when the installed version changes.
PINNED_VERSION = "0.174.0-alpha.17"

ITEM_TOOL = {
    "commandExecution": ToolCategory.SHELL,
    "fileChange": ToolCategory.EDIT,
    "mcpToolCall": ToolCategory.OTHER,
    "dynamicToolCall": ToolCategory.OTHER,
    "collabAgentToolCall": ToolCategory.OTHER,
    "webSearch": ToolCategory.WEB,
    "imageView": ToolCategory.READ,
    "enteredReviewMode": ToolCategory.REVIEW,
}
NON_TOOL_ITEMS = {"userMessage", "hookPrompt", "agentMessage", "functionCallOutput", "plan", "reasoning",
                  "sleep", "imageGeneration", "exitedReviewMode", "contextCompaction", "subAgentActivity"}
APPROVAL_REQUESTS = {"item/commandExecution/requestApproval": "commandExecution",
                     "item/fileChange/requestApproval": "fileChange",
                     "item/permissions/requestApproval": "permissions",
                     "applyPatchApproval": "fileChange",      # v1 legacy
                     "execCommandApproval": "commandExecution"}  # v1 legacy
INPUT_REQUESTS = {"item/tool/requestUserInput", "mcpServer/elicitation/request"}
# Plans observed or documented for ChatGPT sign-in; any of them means usage is covered by the subscription.
SUBSCRIPTION_PLANS = {"free", "go", "plus", "pro", "team", "business", "enterprise", "edu"}


class CodexAdapter(ProviderAdapter):
    kind = ProviderKind.CODEX

    def descriptor(self) -> ProviderDescriptor:
        def ce(cap, lvl, via, conf="H", notes="", ver=V.FIXTURE_TESTED):
            return CapabilityEntry(capability=cap, level=lvl, verification=ver, via=via,
                                   notes=notes, doc_url=DOC, doc_observed_at=DOC_AT, confidence=conf)
        return ProviderDescriptor(
            kind=self.kind, display_name="Codex", friend_names=["치이카와"],
            adapter_version=self.adapter_version, integration="local_cli",
            capabilities=[
                ce(C.OBSERVE, L.SUPPORTED, "thread/list (sourceKinds cli,vscode) + thread/status/changed + turn/item notifications",
                   notes="thread/list read on the user's Mac 2026-12-29 (5 vscode threads). Live turn/item events not yet seen",
                   ver=V.DEVICE_VERIFIED),
                ce(C.DISPATCH, L.SUPPORTED, "thread/start + turn/start"),
                ce(C.APPROVE, L.SUPPORTED, "server request item/commandExecution|fileChange|permissions/requestApproval"),
                ce(C.CANCEL, L.SUPPORTED, "turn/interrupt"),
                ce(C.RESUME, L.SUPPORTED, "thread/resume"),
                ce(C.QUOTA, L.SUPPORTED, "account/rateLimits/read (+account/rateLimits/updated)",
                   notes="read on the user's Mac 2026-12-29, codex-cli 0.174.0-alpha.17", ver=V.DEVICE_VERIFIED),
                ce(C.CONTEXT, L.PARTIAL, "thread/tokenUsage/updated (schema-pinned, live event not yet seen)",
                   notes="window denominator only if modelContextWindow present"),
                ce(C.IMPORT, L.SUPPORTED, "thread/read, thread/items/list"),
                ce(C.DEEP_LINK, L.UNKNOWN, "none documented", conf="L"),
            ],
        )

    def probe_plan(self) -> list[ProbeStep]:
        return [
            ProbeStep("codex.version", ["codex", "--version"], "installed version"),
            ProbeStep("codex.schema", ["codex", "app-server", "generate-json-schema", "--out", "{EVIDENCE}/codex-schema"],
                      "pin exact field names for this version", expect="files incl. rateLimits / tokenUsage types"),
            ProbeStep("codex.rpc.rateLimits", ["codex", "app-server"], "initialize then account/rateLimits/read (no model turn)",
                      expect="rateLimits.primary.usedPercent etc."),
            ProbeStep("codex.rpc.threadList", ["codex", "app-server"], "thread/list limit 20, metadata only"),
        ]

    # ------------------------------------------------------------ requests
    @staticmethod
    def handshake(client_version: str) -> list[dict[str, Any]]:
        return [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"clientInfo": {"name": "nyang_studio", "title": "냥's 작업실", "version": client_version}}},
            {"jsonrpc": "2.0", "method": "initialized"},
        ]

    def build_dispatch(self, *, prompt: str, cwd: str, user_task_id: Optional[str] = None, sandbox: str = "workspace-write",
                       approval_policy: str = "on-request", **kw: Any) -> CommandSpec:
        require_user_task(user_task_id)  # user rule: spend quota only on user-issued tasks
        if approval_policy == "never" or sandbox == "danger-full-access":
            raise ValueError("Studio never dispatches with approvals off or full access")
        msgs = self.handshake(kw.get("client_version", "0.0.1")) + [
            {"jsonrpc": "2.0", "id": 2, "method": "thread/start",
             "params": {"cwd": cwd, "sandbox": sandbox, "approvalPolicy": approval_policy}},
            # turn/start is sent after thread/started gives the thread id:
            {"jsonrpc": "2.0", "id": 3, "method": "turn/start",
             "params": {"threadId": "{THREAD_ID}", "input": [{"type": "text", "text": prompt}]}},
        ]
        return CommandSpec(argv=["codex", "app-server"], stdin_jsonrpc=msgs,
                           notes="param names for thread/start must be checked against generated schema")

    # ------------------------------------------------------------ normalize
    def normalize(self, raw: Any, ctx: NormalizeContext) -> NormalizeResult:
        """``raw`` is one JSON-RPC message or a list of them."""
        res = NormalizeResult()
        msgs = raw if isinstance(raw, list) else [raw]
        for seq, m in enumerate(msgs):
            res.extend(self._one(m, ctx, seq))
        return res

    def _one(self, m: dict[str, Any], ctx: NormalizeContext, seq: int) -> NormalizeResult:
        r = NormalizeResult()
        method = m.get("method")
        p = m.get("params") or {}
        result = m.get("result")
        if method is None and isinstance(result, dict):
            if "rateLimits" in result or "rateLimitsByLimitId" in result:
                r.quotas += self._rate_limits(result, ctx)
                r.account_meta.update(self._account_meta(result))
            if isinstance(result.get("data"), list):  # thread/list
                for t in result["data"]:
                    if isinstance(t, dict) and t.get("id"):
                        self._thread_seen(t, r, ctx)
            if isinstance(result.get("thread"), dict):  # thread/read, thread/start response
                self._thread_seen(result["thread"], r, ctx)
            return r
        if method is None:
            return r
        tid = p.get("threadId") or (p.get("thread") or {}).get("id")
        if method == "thread/started":
            if isinstance(p.get("thread"), dict):
                self._thread_seen(p["thread"], r, ctx, event=E.SESSION_STARTED)
            else:
                r.events.append(mk_event(self.kind, SRC, ctx, E.SESSION_STARTED, tid))
        elif method == "thread/status/changed":
            r.events.append(self._status_event(tid, p.get("status") or {}, ctx))
        elif method == "thread/closed":
            r.events.append(mk_event(self.kind, SRC, ctx, E.SESSION_ENDED, tid, {"reason": "closed"}))
        elif method == "turn/started":
            r.events.append(mk_event(self.kind, SRC, ctx, E.TURN_STARTED, tid,
                                     {"turn_id": (p.get("turn") or {}).get("id")}))
        elif method == "turn/completed":
            turn = p.get("turn") or {}
            status = turn.get("status", "completed")  # completed | interrupted | failed | inProgress
            et = E.TURN_INTERRUPTED if status == "interrupted" else E.TURN_COMPLETED
            r.events.append(mk_event(self.kind, SRC, ctx, et, tid, {"status": status, "turn_id": turn.get("id"),
                                                                     "duration_ms": turn.get("durationMs")}))
        elif method in ("item/started", "item/completed"):
            item = p.get("item") or {}
            itype = item.get("type")
            if itype == "contextCompaction" and method == "item/completed":
                r.events.append(mk_event(self.kind, SRC, ctx, E.CONTEXT_UPDATED, tid, {"compaction": True}))
                return r
            if itype == "subAgentActivity" and method == "item/started":
                r.events.append(mk_event(self.kind, SRC, ctx, E.SUBAGENT_LINKED, tid, {"item_id": item.get("id")}))
                return r
            if itype in NON_TOOL_ITEMS or itype is None:
                return r
            cat = ITEM_TOOL.get(itype, ToolCategory.OTHER)
            if itype == "commandExecution" and looks_like_test(item.get("command")):
                cat = ToolCategory.TEST
            et = E.TOOL_STARTED if method == "item/started" else E.TOOL_COMPLETED
            payload = {"tool_category": cat.value, "item_id": item.get("id"), "item_type": itype}
            if method == "item/completed" and item.get("status"):
                payload["status"] = item["status"]  # inProgress | completed | failed | declined
            r.events.append(mk_event(self.kind, SRC, ctx, et, tid, payload))
        elif method in APPROVAL_REQUESTS:
            # server -> client request with an id; observe mode leaves the answer to the user in Codex
            r.events.append(mk_event(self.kind, SRC, ctx, E.APPROVAL_REQUESTED, tid, {
                "request_id": m.get("id"), "action": APPROVAL_REQUESTS[method],
                "item_id": p.get("itemId"), "reason_present": bool(p.get("reason"))}))
        elif method in INPUT_REQUESTS:
            r.events.append(mk_event(self.kind, SRC, ctx, E.INPUT_REQUESTED, tid, {"request_id": m.get("id")}))
        elif method == "serverRequest/resolved":
            r.events.append(mk_event(self.kind, SRC, ctx, E.APPROVAL_RESOLVED, tid,
                                     {"request_id": p.get("requestId"), "decision": "unknown"}))
        elif method == "thread/tokenUsage/updated":
            tu = p.get("tokenUsage") or {}
            last = tu.get("last") or {}
            total = tu.get("total") or {}
            window = tu.get("modelContextWindow")
            # Context = what is in the window now (last turn's input), NOT the cumulative total.
            used = last.get("inputTokens")
            pct = None
            if isinstance(used, int) and isinstance(window, int) and window > 0:
                pct = pct_or_none(round(used * 100 / window, 2))
            r.contexts[tid] = ContextSample(
                used_tokens=used, window_tokens=window, used_pct=pct,
                basis="model_window" if window else "unknown",
                input_tokens=last.get("inputTokens"), output_tokens=last.get("outputTokens"),
                cached_tokens=last.get("cachedInputTokens"), observed_at=ctx.observed_at, source=SRC,
                quality=Quality.DERIVED if pct is not None else (Quality.VERIFIED if used is not None else Quality.UNAVAILABLE),
            )
            r.events.append(mk_event(self.kind, SRC, ctx, E.CONTEXT_UPDATED, tid,
                                     {"used_tokens": used, "window_tokens": window, "used_pct": pct,
                                      "cumulative_total_tokens": total.get("totalTokens")}))
        elif method == "thread/compacted":
            r.events.append(mk_event(self.kind, SRC, ctx, E.CONTEXT_UPDATED, tid, {"compaction": True}))
        elif method == "account/rateLimits/updated":
            r.quotas += self._rate_limits(p, ctx)
            r.account_meta.update(self._account_meta(p))
        elif method == "error":
            if p.get("willRetry"):
                return r  # transient; Codex retries by itself
            err = p.get("error") or {}
            r.events.append(mk_event(self.kind, SRC, ctx, E.RUN_FAILED, tid,
                                     {"code": err.get("codexErrorInfo") if isinstance(err, dict) else None}))
        return r

    def _status_event(self, tid: Any, status: dict, ctx: NormalizeContext):
        return mk_event(self.kind, SRC, ctx, E.SESSION_STATUS, tid,
                        {"thread_status": status.get("type", "notLoaded"),
                         "active_flags": list(status.get("activeFlags") or [])})

    def _thread_seen(self, t: dict, r: NormalizeResult, ctx: NormalizeContext, event=E.SESSION_DISCOVERED) -> None:
        """Keep only safe metadata. Dropped on purpose: preview (first user message), name (title),
        path (file on disk), gitInfo, full cwd, sessionId, projectId, agentNickname."""
        ref = t["id"]
        status = t.get("status") or {}
        src = t.get("source")
        r.sessions_seen[ref] = {"model_id": t.get("model"), "status": status.get("type"),
                                "source_kind": src if isinstance(src, str) else None,
                                "cwd_label": _label(t.get("cwd")),
                                "last_activity_at": epoch_to_dt(t.get("updatedAt"))}
        r.events.append(mk_event(self.kind, SRC, ctx, event, ref, {"source_kind": src if isinstance(src, str) else None}))
        r.events.append(self._status_event(ref, status, ctx))

    @staticmethod
    def _account_meta(body: dict[str, Any]) -> dict[str, Any]:
        """accountId is deliberately ignored. planType tells us usage is subscription-covered."""
        rl = body.get("rateLimits") or {}
        plan = rl.get("planType") if isinstance(rl, dict) else None
        meta: dict[str, Any] = {}
        if isinstance(plan, str):
            meta["plan_label"] = plan
            if plan in SUBSCRIPTION_PLANS:
                meta["billing_mode"] = "subscription"
                meta["auth_mode"] = "subscription_login"
        return meta

    def _rate_limits(self, body: dict[str, Any], ctx: NormalizeContext) -> list[QuotaWindow]:
        snaps: list[tuple[str, dict]] = []
        by_id = body.get("rateLimitsByLimitId")
        if isinstance(by_id, dict) and by_id:
            snaps = [(k, v) for k, v in by_id.items() if isinstance(v, dict)]
        elif isinstance(body.get("rateLimits"), dict):
            rl = body["rateLimits"]
            snaps = [(rl.get("limitId") or "codex", rl)]
        out: list[QuotaWindow] = []
        for limit_id, snap in snaps:
            group = snap.get("limitName") or snap.get("limitId") or limit_id
            reached = snap.get("rateLimitReachedType")
            for bucket in ("primary", "secondary"):
                w = snap.get(bucket)
                if not isinstance(w, dict):
                    continue
                used_raw = w.get("usedPercent")
                used = pct_or_none(used_raw)
                bad = used_raw is not None and used is None
                out.append(QuotaWindow(
                    provider=self.kind, provider_account_id=ctx.provider_account_id,
                    model_group=str(group), bucket_id=bucket,
                    label=snap.get("normalModelSlug"),
                    window_minutes=w.get("windowDurationMins"),
                    unit="percent",
                    used_pct=used,
                    remaining_pct=remaining_from_used(used),
                    resets_at=epoch_to_dt(w.get("resetsAt")),
                    observed_at=ctx.observed_at, source=f"{SRC}:account/rateLimits",
                    quality=Quality.UNAVAILABLE if used is None else Quality.VERIFIED,
                    error_code="out_of_range" if bad else (None if used is not None else "missing_usedPercent"),
                    limit_reached=True if reached else (bool(snap.get("spendControlReached")) or None),
                    origin=ctx.origin,
                ))
        return out


def _label(cwd: Any) -> Any:
    """Keep only the last path segment; full local paths are not sent to the server."""
    if not isinstance(cwd, str) or not cwd:
        return None
    return cwd.rstrip("/").split("/")[-1]
