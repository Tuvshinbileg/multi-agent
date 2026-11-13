"""Shared helpers of the Orchestrator tools: scope checks, side-effect events, JSON results."""

import dataclasses
import json
from datetime import date, datetime
from typing import Any

from langgraph.config import get_stream_writer

from src.domain.modules.case.entity import Alert
from src.domain.modules.chat.entity import AlertEvent, ChatEvent
from src.domain.shared.exceptions import DomainError, ValidationError

# Shared PII filter (A2); the lead moves it to a shared module at merge.
from src.domain.shared.protected import sanitize
from src.infra.agent.context import AgentContext
from src.infra.agent.pii import scrub_text


class ToolRefusal(DomainError):
    """The tool may not run in this turn (outside the case scope, decision without DecisionPanel)."""


def check_scope(ctx: AgentContext, application_id: int) -> None:
    """A case-scoped thread only touches its own application (docs/agent-design.md §5.3)."""
    if ctx.case_id is not None and application_id != ctx.case_id:
        raise ToolRefusal(
            f"Энэ чат #{ctx.case_id} кейсэд хамаарна. #{application_id} хүсэлтийн талаар ерөнхий чатаас асууна уу."
        )


def emit(event: ChatEvent) -> None:
    """Side-effect event (alert, assessment, progress, focus) for the SSE adapter. Persist first, then emit."""
    get_stream_writer()(event)


async def persist_alerts(ctx: AgentContext, application_id: int, alerts: list[Alert]) -> list[Alert]:
    """Raise on the case, then emit the ones that changed: new ids, and re-raised ids whose content was refreshed
    (they carry their stored resolution). Unchanged re-raises are already on the case and not emitted again."""
    if not alerts:
        return []
    saved = await ctx.services.cases.raise_alerts(application_id, alerts)
    for alert in saved:
        emit(AlertEvent(alert=alert))
    return saved


def call_key(name: str, args: Any) -> str:
    """Identity of a tool call: the same tool with the same arguments."""
    return name + json.dumps(args or {}, sort_keys=True, ensure_ascii=False, default=str)


def _default(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return dataclasses.asdict(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def result(payload: Any) -> str:
    """Tool result as compact JSON for the model: protected attributes (age, gender, birth date) dropped and
    every register masked by A2's `sanitize()`, then scrubbed once more as text (last guard)."""
    plain = json.loads(json.dumps(payload, ensure_ascii=False, default=_default))
    return scrub_text(json.dumps(sanitize(plain), ensure_ascii=False, separators=(",", ":")))


def tool_error(exc: DomainError) -> str:
    """ToolNode handler for business errors: the model gets the message and explains it to the officer.

    Other exceptions are not caught here; they end the turn with an `error` event.
    """
    if isinstance(exc, ValidationError):
        return result({"error": "validation", "errors": exc.errors})
    return result({"error": str(exc) or type(exc).__name__})
