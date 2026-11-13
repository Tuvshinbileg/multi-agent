"""POST /api/applicants/lookup (LoanLookup)."""

from dependency_injector.wiring import Provide, inject
from fastapi import APIRouter, Depends

from src.api.schemas.applicant import ApplicantLookupResponse, LookupApplicant, LookupRequest
from src.api.schemas.application import ApplicationRow
from src.config.dependency import Container
from src.domain.modules.applicant.service import IApplicantService

router = APIRouter(tags=["applicants"])


@router.post("/applicants/lookup", response_model=ApplicantLookupResponse)
@inject
async def lookup_applicant(
    body: LookupRequest,
    service: IApplicantService = Depends(Provide[Container.applicant_service]),
) -> ApplicantLookupResponse:
    found = await service.lookup(body.register_no)
    a = found.applicant
    return ApplicantLookupResponse(
        applicant=LookupApplicant(
            full_name=a.full_name,
            register_masked=a.register_masked,
            phone=a.phone_masked,
            employment_type=a.employment_type,
            monthly_income=a.monthly_income,
            customer_since=a.customer_since.isoformat(),
            active_loans=a.active_loans,
            overdue_loans=a.overdue_loans,
        ),
        applications=[
            ApplicationRow(
                id=s.id,
                loan_type=s.loan_type,
                amount=s.amount,
                term_months=s.term_months,
                status=s.status,
                submitted_at=s.submitted_at.isoformat(),
            )
            for s in found.applications
        ],
    )
