"""POST /api/statements/analyze (multipart) and GET /api/cases/{id}/statements."""

from typing import Any, cast

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile

from src.api.schemas.statement import StatementAnalysisResponse
from src.config.dependency import Container
from src.domain.modules.agents.service import IEvidenceFollowUp
from src.domain.modules.statement.entity import StatementAnalysis
from src.domain.modules.statement.service import IStatementService
from src.domain.shared.codes import STATEMENT_MAX_MB, Bank

router = APIRouter(tags=["statements"])

_READ_LIMIT = STATEMENT_MAX_MB * 1024 * 1024 + 1  # one byte over the limit is enough for the service to refuse it


def to_response(analysis: StatementAnalysis) -> dict[str, Any]:
    """Like the mock, optional keys are left out instead of sent as null (salary stays: it is `… | null`)."""
    body = StatementAnalysisResponse.model_validate(analysis).model_dump(mode="json")
    if body["application_id"] is None:
        del body["application_id"]
    for flag in body["flags"]:
        if flag["transaction_ids"] is None:
            del flag["transaction_ids"]
    return body


def _application_id(raw: str | None) -> int | None:
    """Number(form.get("application_id")) in the mock: anything that isn't a whole number means none."""
    raw = (raw or "").strip()
    return int(raw) if raw.isdigit() else None


@router.post("/statements/analyze", response_model=StatementAnalysisResponse, response_model_exclude_unset=True)
@inject
async def analyze_statement(
    background: BackgroundTasks,
    bank: str = Form(""),
    file: UploadFile | None = File(None),
    application_id: str | None = Form(None),
    service: IStatementService = Depends(Provide[Container.statement_service]),
    followup: IEvidenceFollowUp = Depends(Provide[Container.evidence_followup]),
) -> dict[str, Any]:
    pdf = await file.read(_READ_LIMIT) if file is not None else b""
    analysis = await service.analyze(
        bank=cast(Bank, bank),  # validated by the service (422 {"errors": {"bank": ...}})
        file_name=(file.filename if file is not None else None) or "statement.pdf",
        pdf=pdf,
        application_id=_application_id(application_id),
    )
    if analysis.application_id is not None:  # saved on the case (an unknown case id saves nothing)
        background.add_task(followup.run, analysis.application_id, "statement")
    return to_response(analysis)


@router.get(
    "/cases/{application_id}/statements",
    response_model=list[StatementAnalysisResponse],
    response_model_exclude_unset=True,
)
@inject
async def case_statements(
    application_id: int,
    service: IStatementService = Depends(Provide[Container.statement_service]),
) -> list[dict[str, Any]]:
    """Statements analysed for the case, newest first."""
    return [to_response(a) for a in await service.list_for_case(application_id)]
