"""Provider command builders for chat (typed payloads the Runner executes; no shell).

Pinned against the user's Mac on 2026-12-29:
- Codex 0.174.0-alpha.17 schema: thread/start{cwd, sandbox, approvalPolicy, model},
  thread/resume{threadId, cwd, model}, turn/start{threadId, input[UserInput], model, effort},
  UserInput = text{text} | localImage{path} | mention{name, path}; turn/steer{threadId,
  expectedTurnId, input}; turn/interrupt; approval responses accept|acceptForSession|decline|cancel;
  model/list → supportedReasoningEfforts per model.
- Claude Code 2.1.358 help: -p, --input-format stream-json, --output-format stream-json,
  --include-partial-messages, --permission-prompt-tool stdio (can_use_tool control requests;
  checked on 2027-01-01 with this version against a local fake API, no model used), --verbose, -r/--resume, --session-id, --model (aliases fable/opus/
  sonnet or full name), --effort low|medium|high|xhigh|max, --permission-mode, --add-dir.
- Antigravity 1.6.5: `agy acp` (stdio JSON-RPC, Agent Client Protocol); top-level --effort
  none|low|medium|high|xhigh|max, --model. ACP model switching is not confirmed → not offered.
"""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Optional

from ..domain.models import ProviderKind
from .models import Attachment, Conversation

CLAUDE_EFFORTS = ["low", "medium", "high", "xhigh", "max"]
CLAUDE_MODEL_ALIASES = ["fable", "opus", "sonnet"]
AGY_EFFORTS = ["none", "low", "medium", "high", "xhigh", "max"]
SAFE_CODEX_SANDBOX = {"read-only", "workspace-write"}
SAFE_CODEX_APPROVAL = {"untrusted", "on-request"}
SAFE_CLAUDE_PERMISSION = {"default", "plan", "acceptEdits"}
SAFE_AGY_MODE = {"plan", "accept-edits"}
APPROVAL_DECISIONS = {"approve": "accept", "approve_session": "acceptForSession", "deny": "decline"}
CLAUDE_DECISIONS = {"approve": "allow", "approve_session": "allow_session", "deny": "deny"}


class UnsupportedOption(ValueError):
    pass


def _check_effort(provider: ProviderKind, effort: Optional[str], allowed: Optional[list[str]]) -> None:
    if effort is None:
        return
    if allowed is None:
        raise UnsupportedOption(f"{provider.value}: effort selection is not supported here")
    if effort not in allowed:
        raise UnsupportedOption(f"{provider.value}: effort must be one of {allowed}")


def file_path(a: Attachment) -> str:
    """Placeholder the Mac Runner turns into its own local copy of the file (downloaded from the
    server by sha256 and checked), so payloads never carry server paths."""
    return "{FILE_PATH:%s}" % a.sha256


# ------------------------------------------------------------------ Codex
def codex_start_turn(conv: Conversation, text: str, atts: list[Attachment], *, sandbox: str = "workspace-write",
                     approval_policy: str = "on-request", model_efforts: Optional[dict[str, list[str]]] = None) -> dict:
    if sandbox not in SAFE_CODEX_SANDBOX or approval_policy not in SAFE_CODEX_APPROVAL:
        raise UnsupportedOption("Studio never runs Codex with approvals off or full access")
    m, e = conv.choice.model, conv.choice.effort
    if e is not None and model_efforts is not None:
        _check_effort(ProviderKind.CODEX, e, model_efforts.get(m or "", sum(model_efforts.values(), [])))
    inputs: list[dict] = [{"type": "text", "text": text}]
    for a in atts:
        inputs.append({"type": "localImage", "path": file_path(a)} if a.kind == "image"
                      else {"type": "mention", "name": a.filename, "path": file_path(a)})
    steps: list[dict] = []
    if conv.provider_session_ref:
        steps.append({"method": "thread/resume", "params": {"threadId": conv.provider_session_ref,
                                                            "cwd": conv.work_folder, **({"model": m} if m else {})}})
        thread = conv.provider_session_ref
    else:
        steps.append({"method": "thread/start", "params": {"cwd": conv.work_folder, "sandbox": sandbox,
                                                           "approvalPolicy": approval_policy,
                                                           **({"model": m} if m else {})}})
        thread = "{THREAD_ID}"  # filled by the Runner from the thread/start result only
    turn = {"threadId": thread, "input": inputs}
    if m:
        turn["model"] = m
    if e:
        turn["effort"] = e
    steps.append({"method": "turn/start", "params": turn})
    return {"transport": "codex_app_server", "steps": steps}


def codex_steer(conv: Conversation, text: str, turn_id: str) -> dict:
    return {"transport": "codex_app_server", "steps": [{"method": "turn/steer", "params": {
        "threadId": conv.provider_session_ref, "expectedTurnId": turn_id, "input": [{"type": "text", "text": text}]}}]}


def codex_interrupt(conv: Conversation, turn_id: Optional[str]) -> dict:
    return {"transport": "codex_app_server", "steps": [{"method": "turn/interrupt", "params": {
        "threadId": conv.provider_session_ref, **({"turnId": turn_id} if turn_id else {})}}]}


def codex_approval(request_id: Any, decision: str) -> dict:
    return {"transport": "codex_app_server", "respond": {"id": request_id,
                                                         "result": {"decision": APPROVAL_DECISIONS[decision]}}}


# ------------------------------------------------------------------ Claude Code
def claude_start_turn(conv: Conversation, text: str, atts: list[Attachment], *,
                      permission_mode: str = "default", new_session_id: Optional[str] = None) -> dict:
    if permission_mode not in SAFE_CLAUDE_PERMISSION:
        raise UnsupportedOption("Studio never runs Claude Code with bypassPermissions")
    _check_effort(ProviderKind.CLAUDE_CODE, conv.choice.effort, CLAUDE_EFFORTS)
    argv = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--include-partial-messages", "--permission-mode", permission_mode,
            # permission questions come out as control_request lines and wait for the user's answer;
            # a question with choices has no card here, so Claude asks it in plain words instead
            "--permission-prompt-tool", "stdio", "--disallowedTools", "AskUserQuestion"]
    if conv.provider_session_ref:
        argv += ["--resume", conv.provider_session_ref]
    elif new_session_id:
        argv += ["--session-id", new_session_id]
    if conv.choice.model:
        argv += ["--model", conv.choice.model]
    if conv.choice.effort:
        argv += ["--effort", conv.choice.effort]
    files = [a for a in atts if a.kind == "file"]
    if files:
        argv += ["--add-dir", "{ATT_DIR}"]
    content: list[dict] = [{"type": "text", "text": text}]
    for a in atts:
        if a.kind == "image":
            content.append({"type": "image", "source": {"type": "base64", "media_type": a.mime,
                                                        "data": "{FILE_BASE64:%s}" % a.sha256}})
        else:
            content.append({"type": "text", "text": f"첨부 파일: {file_path(a)}"})
    stdin = [{"type": "user", "message": {"role": "user", "content": content}}]
    return {"transport": "claude_print_stream", "argv": argv, "cwd": conv.work_folder, "stdin_ndjson": stdin}


def claude_steer(conv: Conversation, text: str) -> dict:
    # stream-json input queues further user messages into the running print session
    return {"transport": "claude_print_stream", "stdin_ndjson": [
        {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}]}


def claude_approval(request_id: Any, decision: str) -> dict:
    """Only the choice travels: the Runner fills in the exact input Claude asked about."""
    return {"transport": "claude_print_stream", "respond": {"request_id": str(request_id),
                                                            "behavior": CLAUDE_DECISIONS[decision]}}


def claude_interrupt(conv: Conversation) -> dict:
    return {"transport": "claude_print_stream", "signal": "SIGINT"}


# ------------------------------------------------------------------ Antigravity (ACP)
def agy_start_turn(conv: Conversation, text: str, atts: list[Attachment], *, mode: str = "plan") -> dict:
    if mode not in SAFE_AGY_MODE:
        raise UnsupportedOption("Studio never runs Antigravity in auto/skip-permission mode")
    if conv.choice.model or conv.choice.effort:
        raise UnsupportedOption("antigravity: model/effort switching over ACP is not confirmed yet")
    prompt: list[dict] = [{"type": "text", "text": text}]
    for a in atts:
        if a.kind == "image":
            prompt.append({"type": "image", "mimeType": a.mime, "data": "{FILE_BASE64:%s}" % a.sha256})
        else:
            prompt.append({"type": "resource_link", "uri": "file://" + file_path(a), "name": a.filename})
    steps: list[dict] = [{"method": "initialize", "params": {"protocolVersion": 1, "clientCapabilities": {}}}]
    if conv.provider_session_ref:
        steps.append({"method": "session/load", "params": {"sessionId": conv.provider_session_ref,
                                                           "cwd": conv.work_folder, "mcpServers": []}})
        sid = conv.provider_session_ref
    else:
        steps.append({"method": "session/new", "params": {"cwd": conv.work_folder, "mcpServers": []}})
        sid = "{SESSION_ID}"
    steps.append({"method": "session/prompt", "params": {"sessionId": sid, "prompt": prompt}})
    return {"transport": "agy_acp", "argv": ["agy", "acp"], "steps": steps}


def agy_interrupt(conv: Conversation) -> dict:
    return {"transport": "agy_acp", "notify": {"method": "session/cancel",
                                               "params": {"sessionId": conv.provider_session_ref}}}


def agy_approval(request_id: Any, option_id: str) -> dict:
    return {"transport": "agy_acp", "respond": {"id": request_id,
                                                "result": {"outcome": {"outcome": "selected", "optionId": option_id}}}}


# ------------------------------------------------------------------ options
def model_options(provider: ProviderKind, codex_models: Optional[list[dict]] = None) -> dict:
    """What the picker may offer. Codex comes from model/list (a free read); the others from CLI help."""
    if provider == ProviderKind.CODEX:
        models = [{"id": m.get("id") or m.get("model"), "label": m.get("displayName"),
                   "efforts": [e.get("reasoningEffort") for e in m.get("supportedReasoningEfforts") or []],
                   "default_effort": m.get("defaultReasoningEffort"), "is_default": m.get("isDefault", False)}
                  for m in (codex_models or []) if not m.get("hidden")]
        return {"provider": "codex", "model_select": True, "effort_select": True, "models": models,
                "source": "app-server model/list" if codex_models else "not read yet (Runner reads model/list, free)"}
    if provider == ProviderKind.CLAUDE_CODE:
        return {"provider": "claude_code", "model_select": True, "effort_select": True,
                "models": [{"id": a, "label": a, "efforts": CLAUDE_EFFORTS} for a in CLAUDE_MODEL_ALIASES],
                "free_text_model": True, "source": "claude --help 2.1.358"}
    if provider == ProviderKind.ANTIGRAVITY:
        return {"provider": "antigravity", "model_select": False, "effort_select": False, "models": [],
                "note": "ACP 세션에서 모델·추론 강도 바꾸기는 아직 확인 안 됨 (CLI print 모드에는 --model, --effort 있음)",
                "source": "agy --help 1.6.5"}
    return {"provider": provider.value, "model_select": False, "effort_select": False, "models": [],
            "note": "외부 서비스 · 채팅 연동 없음"}


def inline_base64(path: str) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode()
