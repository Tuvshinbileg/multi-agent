"""GET /api/cases/{id}/progress · GET/POST /api/cases/{id}/alerts · GET /api/cases/{id}/assessment ·
GET /api/cases/{id}/applicant. (cases/{id}/info and cases/{id}/statements live in info.py / statements.py.)

Responses drop null fields, as the mock (JS undefined) does.
"""

from dataclasses import asdict
from datetime import UTC, datetime

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends

from src.api.schemas.application import ApplicationRow
from src.api.schemas.case import (
    AlertResolveRequest,
    AlertResolveResponse,
    CaseApplicantResponse,
    CaseAssessmentResponse,
    CaseProgressResponse,
    DecisionDTO,
    ProgressEventDTO,
    ScoreFactorDTO,
)
from src.api.schemas.common import AlertResolutionDTO, DocFocusDTO, TrackedAlertDTO
from src.api.schemas.info import InfoFetchResponse
from src.config.dependency import Container
from src.domain.modules.case.entity import Alert
from src.domain.modules.case.service import ICaseService

router = APIRouter(tags=["cases"])


def iso_z(dt: datetime) -> str:
    """UTC, millisecond ISO with Z — what the frontend's Date.toISOString() produces."""
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _alert_dto(a: Alert) -> TrackedAlertDTO:
    return TrackedAlertDTO(
        id=a.id,
        severity=a.severity,
        title=a.title,
        detail=a.detail,
        evidence=a.evidence or None,
        source=a.source,
        focus=DocFocusDTO.model_validate(asdict(a.focus)) if a.focus else None,
        applicant_tab=a.applicant_tab,
        resolution=AlertResolutionDTO(action=a.resolution.action, reason=a.resolution.reason, at=iso_z(a.resolution.at))
        if a.resolution
        else None,
    )


@router.get("/cases/{application_id}/progress", response_model=CaseProgressResponse, response_model_exclude_none=True)
@inject
async def case_progress(
    application_id: int,
    service: ICaseService = Depends(Provide[Container.case_service]),
) -> CaseProgressResponse:
    p = await service.progress(application_id)
    return CaseProgressResponse(
        application_id=p.application_id,
        current_step=p.current_step,
        state=p.state,
        events=[ProgressEventDTO(step=e.step, date=e.date, note=e.note) for e in p.events],
    )


@router.get("/cases/{application_id}/alerts", response_model=list[TrackedAlertDTO], response_model_exclude_none=True)
@inject
async def case_alerts(
    application_id: int,
    service: ICaseService = Depends(Provide[Container.case_service]),
) -> list[TrackedAlertDTO]:
    return [_alert_dto(a) for a in await service.alerts(application_id)]


@router.post("/cases/{application_id}/alerts", response_model=AlertResolveResponse)
@inject
async def resolve_case_alert(
    application_id: int,
    body: AlertResolveRequest,
    service: ICaseService = Depends(Provide[Container.case_service]),
) -> AlertResolveResponse:
    # The alert travels with the resolution: if it isn't stored on the case yet (an agent alert shown in
    # chat), it is stored from these fields. A stored alert keeps its own severity and details.
    alert = Alert(id=body.alert_id, severity="warning", title=body.title, source=body.source)
    await service.resolve_alert(application_id, alert, body.action, body.reason)
    return AlertResolveResponse(ok=True)


@router.get(
    "/cases/{application_id}/assessment", response_model=CaseAssessmentResponse, response_model_exclude_none=True
)
@inject
async def case_assessment(
    application_id: int,
    service: ICaseService = Depends(Provide[Container.case_service]),
) -> CaseAssessmentResponse:
    a = await service.assessment(application_id)
    d = a.decision
    return CaseAssessmentResponse(
        application_id=a.application_id,
        recommendation=a.recommendation,
        score=a.score,
        risk_level=a.risk_level,
        dti=a.dti,
        factors=[ScoreFactorDTO(label=f.label, impact=f.impact, detail=f.detail) for f in a.factors],
        summary=a.summary,
        generated_at=iso_z(a.generated_at),
        statement_ids=a.statement_ids,
        alert_ids=a.alert_ids,
        info_fetched=a.info_fetched,
        decision=DecisionDTO(decision=d.decision, comment=d.comment, at=iso_z(d.at)) if d else None,
    )


@router.get("/cases/{application_id}/applicant", response_model=CaseApplicantResponse, response_model_exclude_none=True)
@inject
async def case_applicant(
    application_id: int,
    service: ICaseService = Depends(Provide[Container.case_service]),
) -> CaseApplicantResponse:
    c = await service.applicant(application_id)
    return CaseApplicantResponse(
        application_id=c.application_id,
        history=[
            ApplicationRow(
                id=h.id,
                loan_type=h.loan_type,
                amount=h.amount,
                term_months=h.term_months,
                status=h.status,
                submitted_at=h.submitted_at.isoformat(),
            )
            for h in c.history
        ],
        info={src: InfoFetchResponse.model_validate(asdict(r)) for src, r in c.info.items()},
    )
