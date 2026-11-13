"""POST /api/info/fetch (officer-typed register) and POST /api/cases/{id}/info (register taken from the case)."""

from typing import Any

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, BackgroundTasks, Depends

from src.api.schemas.info import CaseInfoRequest, InfoFetchRequest, InfoFetchResponse
from src.config.dependency import Container
from src.domain.modules.agents.service import IEvidenceFollowUp
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.external_info.service import IInfoService
from src.domain.shared.exceptions import ValidationError

router = APIRouter(tags=["info"])

SOURCE_REQUIRED = "Эх сурвалжаа сонгоно уу."


def to_response(result: InfoFetchResult) -> dict[str, Any]:
    """Like the mock, absent optional keys (tone, empty, income, application_id) are left out, not null."""
    return InfoFetchResponse.model_validate(result).model_dump(mode="json", exclude_none=True)


@router.post("/info/fetch", response_model=InfoFetchResponse, response_model_exclude_none=True)
@inject
async def fetch_info(
    body: InfoFetchRequest,
    background: BackgroundTasks,
    service: IInfoService = Depends(Provide[Container.info_service]),
    followup: IEvidenceFollowUp = Depends(Provide[Container.evidence_followup]),
) -> dict[str, Any]:
    if body.source is None:
        raise ValidationError({"source": SOURCE_REQUIRED})
    result = await service.fetch(body.source, body.register_no, body.application_id)
    # Kept on the case only when the register is the case applicant's: only then is there new case evidence.
    if result.application_id is not None:
        background.add_task(followup.run, result.application_id, result.source)
    return to_response(result)


@router.post("/cases/{application_id}/info", response_model=InfoFetchResponse, response_model_exclude_none=True)
@inject
async def fetch_case_info(
    application_id: int,
    body: CaseInfoRequest,
    background: BackgroundTasks,
    service: IInfoService = Depends(Provide[Container.info_service]),
    followup: IEvidenceFollowUp = Depends(Provide[Container.evidence_followup]),
) -> dict[str, Any]:
    if body.source is None:
        raise ValidationError({"source": SOURCE_REQUIRED})
    result = await service.fetch_for_case(application_id, body.source)
    background.add_task(followup.run, application_id, result.source)  # after the response is sent
    return to_response(result)
