"""POST /api/applications (LoanApplicationForm), GET /api/applications, GET /api/applications/{id}."""

from datetime import date, timedelta
from typing import Annotated, Any, Final

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Body, Depends, Query, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError as PydanticValidationError

from src.api.schemas.application import (
    ApplicationCreateRequest,
    ApplicationDetailResponse,
    ApplicationListItem,
    ApplicationListResponse,
    CreatedApplicationResponse,
)
from src.config.dependency import Container
from src.config.settings import get_settings
from src.domain.modules.application.entity import ApplicationFilter
from src.domain.modules.application.service import ApplicationInput, IApplicationService
from src.domain.shared.codes import LoanType, Status
from src.domain.shared.exceptions import ValidationError

router = APIRouter(tags=["applications"])

# The whole result set is small (one branch's queue); total is counted over this cap.
MAX_ROWS: Final = 5000
_TEXT_FIELDS: Final = ("last_name", "first_name", "register_no", "phone")
_SELECT_FIELDS: Final = ("employment_type", "loan_type")


def _normalize_form(payload: dict[str, Any]) -> dict[str, Any]:
    """The form sends "" for an unselected select and may omit empty inputs.

    Turn those into what the DTO accepts so the service reports them with the form's own messages
    (applications_create_422) instead of generic type errors.
    """
    out = dict(payload)
    for f in _TEXT_FIELDS:
        if out.get(f) is None:
            out[f] = ""
    for f in _SELECT_FIELDS:
        if out.get(f) == "":
            out[f] = None
    return out


@router.post(
    "/applications",
    status_code=status.HTTP_201_CREATED,
    response_model=CreatedApplicationResponse,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": ApplicationCreateRequest.model_json_schema()}},
        }
    },
)
@inject
async def create_application(
    payload: Annotated[dict[str, Any], Body()],
    service: IApplicationService = Depends(Provide[Container.application_service]),
) -> CreatedApplicationResponse:
    try:
        body = ApplicationCreateRequest.model_validate(_normalize_form(payload))
    except PydanticValidationError as e:
        raise RequestValidationError(e.errors()) from e
    # Optional fields stay None here; the service validates them and answers 422 per field.
    created = await service.submit(ApplicationInput(**body.model_dump()))
    assert created.id is not None
    return CreatedApplicationResponse(
        id=created.id,
        loan_type=created.loan_type,
        amount=created.amount,
        term_months=created.term_months,
        status=created.status,
    )


def _week_range(week: str) -> tuple[date, date]:
    """ "current" or any YYYY-MM-DD → that week's Monday..Sunday."""
    try:
        day = (get_settings().DEMO_TODAY or date.today()) if week == "current" else date.fromisoformat(week)
    except ValueError:
        raise ValidationError({"week": "Огноо YYYY-MM-DD хэлбэртэй байна."}) from None
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


@router.get("/applications", response_model=ApplicationListResponse)
@inject
async def list_applications(
    status_: Annotated[list[Status] | None, Query(alias="status")] = None,
    loan_type: Annotated[list[LoanType] | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=100, description='Applicant name or "#id"')] = None,
    week: Annotated[str | None, Query(description='"current" or a date in the week (YYYY-MM-DD)')] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    service: IApplicationService = Depends(Provide[Container.application_service]),
) -> ApplicationListResponse:
    submitted_from, submitted_to = _week_range(week) if week else (None, None)
    rows = await service.search(
        ApplicationFilter(
            status=status_,
            loan_type=loan_type,
            submitted_from=submitted_from,
            submitted_to=submitted_to,
            query=q,
            limit=MAX_ROWS,
        )
    )
    return ApplicationListResponse(
        items=[
            ApplicationListItem(
                id=r.id,
                applicant=r.applicant_name,
                loan_type=r.loan_type,
                amount=r.amount,
                term_months=r.term_months,
                status=r.status,
                submitted_at=r.submitted_at.isoformat(),
            )
            for r in rows[offset : offset + limit]
        ],
        total=len(rows),
    )


@router.get("/applications/{application_id}", response_model=ApplicationDetailResponse)
@inject
async def get_application(
    application_id: int,
    service: IApplicationService = Depends(Provide[Container.application_service]),
) -> ApplicationDetailResponse:
    detail = await service.get(application_id)
    a, p = detail.application, detail.applicant
    assert a.id is not None
    return ApplicationDetailResponse(
        id=a.id,
        applicant=p.full_name,
        register_masked=p.register_masked,
        phone=p.phone_masked,
        employment_type=a.employment_type,
        monthly_income=a.monthly_income,
        customer_since=p.customer_since.isoformat(),
        active_loans=p.active_loans,
        overdue_loans=p.overdue_loans,
        loan_type=a.loan_type,
        amount=a.amount,
        term_months=a.term_months,
        status=a.status,
        submitted_at=a.submitted_at.isoformat(),
    )
