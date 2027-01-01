"""Quota rule from the user (2026-12-29): no provider quota or paid usage is spent except on
work the user explicitly asked for.

Concretely
- Nothing in Studio starts a model turn, prompt or paid call on its own: no probes,
  no test runs, no health checks that talk to a model.
- Background polling may only use calls that cost nothing (Codex account/rateLimits/read
  and thread/list, `agy usage --json` which reports num_turns 0, `claude agents --json`).
- Building a dispatch command needs a user-issued task id AND dispatch switched on.
  Dispatch is off by default and there is no dispatch API route yet.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


class QuotaRuleViolation(PermissionError):
    pass


@dataclass
class SpendPolicy:
    dispatch_enabled: bool = False          # stays off until the user turns it on for user tasks
    allow_model_turn_probes: bool = False   # never true; kept so tests can assert it


POLICY = SpendPolicy()


def require_user_task(user_task_id: Optional[str], policy: SpendPolicy = POLICY) -> None:
    if policy.allow_model_turn_probes:
        raise QuotaRuleViolation("model-turn probes are not allowed by the user's rule")
    if not policy.dispatch_enabled:
        raise QuotaRuleViolation("dispatch is off: Studio only spends quota on a task the user issued")
    if not user_task_id:
        raise QuotaRuleViolation("dispatch needs the id of a task the user issued")
