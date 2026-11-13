"""POST /api/chat → SSE stream of ChatEvent (frontend/src/app/api/mock/chat/route.ts).

Each event is one `data: {json}\\n\\n` frame, in the order tool* → alert* → assessment? → progress? → focus? →
text* → done | error. Null fields are dropped, as the mock (JS undefined) does.
"""

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import asdict
from datetime import UTC, datetime

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from src.api.schemas.base import Schema
from src.api.schemas.case import (
    CaseAssessmentResponse,
    CaseProgressResponse,
    DecisionDTO,
    ProgressEventDTO,
    ScoreFactorDTO,
)
from src.api.schemas.chat import (
    AlertEventDTO,
    AssessmentEventDTO,
    ChatRequest,
    DoneEventDTO,
    ErrorEventDTO,
    FocusEventDTO,
    TextEventDTO,
    ToolEventDTO,
)
from src.api.schemas.chat import (
    ProgressEventDTO as ProgressChatEventDTO,
)
from src.api.schemas.common import DocFocusDTO, SmartAlertDTO
from src.config.dependency import Container
from src.domain.modules.case.entity import Alert, Assessment, CaseProgress
from src.domain.modules.chat.entity import (
    AlertEvent,
    AssessmentEvent,
    ChatEvent,
    DoneEvent,
    ErrorEvent,
    FocusEvent,
    ProgressEvent,
    TextEvent,
    ToolEvent,
)
from src.domain.modules.chat.service import IChatAgent
from src.domain.modules.statement.entity import DocFocus

router = APIRouter(tags=["chat"])
log = logging.getLogger("los.api")

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
STREAM_FAILED = "Туслах хариу өгч чадсангүй. Дахин оролдоно уу."


def _iso_z(dt: datetime) -> str:
    """UTC, millisecond ISO with Z (Date.toISOString())."""
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _focus_dto(f: DocFocus) -> DocFocusDTO:
    return DocFocusDTO.model_validate(asdict(f))


def alert_dto(a: Alert) -> SmartAlertDTO:
    return SmartAlertDTO(
        id=a.id,
        severity=a.severity,
        title=a.title,
        detail=a.detail,
        evidence=a.evidence or None,
        source=a.source,
        focus=_focus_dto(a.focus) if a.focus else None,
        applicant_tab=a.applicant_tab,
    )


def assessment_dto(a: Assessment) -> CaseAssessmentResponse:
    return CaseAssessmentResponse(
        application_id=a.application_id,
        recommendation=a.recommendation,
        score=a.score,
        risk_level=a.risk_level,
        dti=a.dti,
        factors=[ScoreFactorDTO(label=f.label, impact=f.impact, detail=f.detail) for f in a.factors],
        summary=a.summary,
        generated_at=_iso_z(a.generated_at),
        statement_ids=a.statement_ids,
        alert_ids=a.alert_ids,
        info_fetched=a.info_fetched,
        decision=DecisionDTO(decision=a.decision.decision, comment=a.decision.comment, at=_iso_z(a.decision.at))
        if a.decision
        else None,
    )


def progress_dto(p: CaseProgress) -> CaseProgressResponse:
    return CaseProgressResponse(
        application_id=p.application_id,
        current_step=p.current_step,
        state=p.state,
        events=[ProgressEventDTO(step=e.step, date=e.date, note=e.note) for e in p.events],
    )


def event_dto(e: ChatEvent) -> Schema:
    match e:
        case ToolEvent(name=name):
            return ToolEventDTO(type="tool", name=name)
        case AlertEvent(alert=alert):
            return AlertEventDTO(type="alert", alert=alert_dto(alert))
        case AssessmentEvent(assessment=assessment):
            return AssessmentEventDTO(type="assessment", assessment=assessment_dto(assessment))
        case ProgressEvent(progress=progress):
            return ProgressChatEventDTO(type="progress", progress=progress_dto(progress))
        case FocusEvent(focus=focus):
            return FocusEventDTO(type="focus", focus=_focus_dto(focus))
        case TextEvent(delta=delta):
            return TextEventDTO(type="text", delta=delta)
        case DoneEvent():
            return DoneEventDTO(type="done")
        case ErrorEvent(message=message):
            return ErrorEventDTO(type="error", message=message)
    raise TypeError(f"unknown chat event {type(e).__name__}")


def sse_frame(dto: Schema) -> str:
    body = json.dumps(dto.model_dump(mode="json", exclude_none=True), ensure_ascii=False, separators=(",", ":"))
    return f"data: {body}\n\n"


async def _frames(events: AsyncIterator[ChatEvent]) -> AsyncIterator[str]:
    """Stops after the first done / error; a failing agent still ends the stream with `error`."""
    try:
        async for e in events:
            yield sse_frame(event_dto(e))
            if isinstance(e, DoneEvent | ErrorEvent):
                return
    except Exception:
        log.exception("chat stream failed")
        yield sse_frame(ErrorEventDTO(type="error", message=STREAM_FAILED))
        return
    yield sse_frame(ErrorEventDTO(type="error", message=STREAM_FAILED))  # ended without done


@router.post("/chat")
@inject
async def chat(
    body: ChatRequest,
    agent: IChatAgent = Depends(Provide[Container.chat_agent]),
) -> StreamingResponse:
    return StreamingResponse(
        _frames(agent.stream(body.thread_id, body.message)),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
