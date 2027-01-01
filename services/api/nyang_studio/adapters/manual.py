"""Muse (도라미·햄토리), Pickle (모몽가), ChatGPT Dots (여우): manual providers (ADR-0005).

No official interface lets an outside app read their status or send them work
(checked 2026-12-29). Studio offers: a copyable brief, opening the service, importing
results, and a user-set status with ``last_user_sync_at``. Characters show MANUAL,
never an animated "working" state.
"""
from __future__ import annotations

from typing import Any

from ..domain.models import (
    Capability as C,
    CapabilityEntry,
    EventType as E,
    ManualBrief,
    ProviderDescriptor,
    ProviderKind,
    Quality,
    SupportLevel as L,
    Verification as V,
)
from ._common import mk_event
from .base import NormalizeContext, NormalizeResult, ProviderAdapter

MANUAL_STATUSES = ("not_started", "sent_to_service", "in_progress_reported", "done_reported", "blocked_reported")


class ManualAdapter(ProviderAdapter):
    display_name: str
    friends: list[str]
    doc_url: str
    open_url: str
    notes: str

    def descriptor(self) -> ProviderDescriptor:
        def ce(cap, lvl, via, conf="H", notes=""):
            return CapabilityEntry(capability=cap, level=lvl, verification=V.DOC_ONLY, via=via, notes=notes,
                                   doc_url=self.doc_url, doc_observed_at="2026-12-29", confidence=conf)
        caps = [
            ce(C.OBSERVE, L.MANUAL, "user-reported status", notes="외부 서비스 · 자동 상태 조회 미지원"),
            ce(C.DISPATCH, L.MANUAL, "copy brief, user pastes into the service"),
            ce(C.APPROVE, L.UNSUPPORTED, "approvals happen inside the service"),
            ce(C.CANCEL, L.UNSUPPORTED, "inside the service"),
            ce(C.RESUME, L.UNSUPPORTED, "inside the service"),
            ce(C.QUOTA, L.UNKNOWN, "no documented interface", conf="M"),
            ce(C.CONTEXT, L.UNSUPPORTED, "no documented interface", conf="M"),
            ce(C.IMPORT, L.MANUAL, "share link / file / note import"),
            ce(C.DEEP_LINK, L.SUPPORTED, f"open {self.open_url}"),
        ]
        return ProviderDescriptor(kind=self.kind, display_name=self.display_name, friend_names=self.friends,
                                  adapter_version=self.adapter_version, integration="manual",
                                  capabilities=caps, real_connection="manual")

    def build_brief(self, brief: ManualBrief) -> str:
        lines = [
            f"[냥's 작업실 → {brief.employee_name}에게 보내는 업무 브리프]",
            f"목표: {brief.goal}",
            f"결과물 형식: {brief.deliverable_format}",
        ]
        if brief.project:
            lines.append(f"프로젝트: {brief.project}")
        if brief.context:
            lines.append(f"맥락: {brief.context}")
        if brief.constraints:
            lines.append("지켜야 할 것: " + "; ".join(brief.constraints))
        if brief.approval_required_for:
            lines.append("먼저 나에게 확인받을 것: " + "; ".join(brief.approval_required_for))
        lines.append("끝나면 결과 링크나 파일을 알려줘.")
        return "\n".join(lines)

    def normalize(self, raw: Any, ctx: NormalizeContext) -> NormalizeResult:
        """``raw`` = {"employee_ref": str, "status": one of MANUAL_STATUSES, "note": str?}"""
        r = NormalizeResult()
        status = raw.get("status")
        if status not in MANUAL_STATUSES:
            r.warnings.append(f"unknown manual status {status!r}")
            return r
        ref = f"manual:{raw.get('employee_ref', self.kind.value)}"
        r.sessions_seen[ref] = {"manual": True}
        r.events.append(mk_event(self.kind, f"{self.kind.value}-manual", ctx, E.MANUAL_STATUS_SET, ref,
                                 {"manual_status": status, "last_user_sync_at": ctx.observed_at.isoformat()},
                                 quality=Quality.MANUAL))
        return r


class MuseAdapter(ManualAdapter):
    kind = ProviderKind.MUSE
    display_name = "Muse"
    friends = ["도라미", "햄토리"]
    doc_url = "https://ai.meta.com/muse/"
    open_url = "https://ai.meta.com/muse/"
    notes = "Connector API is Muse→services; GitHub/Notion connectors could be a future read-only import bridge."


class PickleAdapter(ManualAdapter):
    kind = ProviderKind.PICKLE
    display_name = "Pickle"
    friends = ["모몽가"]
    doc_url = "https://play.google.com/store/apps/details?id=com.pickle.client"
    open_url = "https://play.google.com/store/apps/details?id=com.pickle.client"
    notes = "Calls, bookings and purchases stay inside Pickle with the user's approval."


class DotsAdapter(ManualAdapter):
    kind = ProviderKind.CHATGPT_DOTS
    display_name = "ChatGPT Dots"
    friends = ["여우"]
    doc_url = "https://openai.com/index/bringing-dots-to-more-people-in-chatgpt/"
    open_url = "https://chatgpt.com/dots/"
    notes = "The general OpenAI API is not a Dots API."
