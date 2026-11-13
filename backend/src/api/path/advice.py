"""POST /api/advice: AdviceRequest → Advice (AdvicePanel)."""

from typing import Annotated, Any

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Body, Depends
from pydantic import ValidationError as PydanticValidationError

from src.api.schemas.advice import AdvicePointDTO, AdviceRequestDTO, AdviceResponse
from src.config.dependency import Container
from src.domain.modules.agents.entity import AdviceRequest
from src.domain.modules.agents.service import IAdviceService
from src.domain.shared.exceptions import ValidationError

router = APIRouter(tags=["advice"])

BAD_REQUEST = "Буруу хүсэлт."


@router.post("/advice", response_model=AdviceResponse)
@inject
async def advise(
    payload: Annotated[dict[str, Any], Body()],
    service: IAdviceService = Depends(Provide[Container.advice_service]),
) -> AdviceResponse:
    # Validated by hand so every malformed body answers like the mock: 422 {errors: {kind: "Буруу хүсэлт."}}.
    try:
        body = AdviceRequestDTO.model_validate(payload)
    except PydanticValidationError as e:
        raise ValidationError({"kind": BAD_REQUEST}) from e
    if not body.data:
        raise ValidationError({"kind": BAD_REQUEST})
    advice = await service.advise(
        AdviceRequest(kind=body.kind, data=body.data, subject=body.subject, application_id=body.application_id)
    )
    return AdviceResponse(
        verdict=advice.verdict,
        headline=advice.headline,
        summary=advice.summary,
        points=[AdvicePointDTO(label=p.label, detail=p.detail, tone=p.tone) for p in advice.points],
        recommendations=advice.recommendations,
        generated_at=advice.generated_at.strftime("%Y-%m-%d %H:%M"),
    )
