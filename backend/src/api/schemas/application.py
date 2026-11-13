from typing import Any

from pydantic import field_validator

from src.api.schemas.base import Schema
from src.domain.shared.codes import EmploymentType, LoanType, Status


class ApplicationCreateRequest(Schema):
    """LoanApplicationForm values. Empty selects arrive as "" / null; the service turns them into field errors."""

    last_name: str
    first_name: str
    register_no: str
    phone: str
    employment_type: EmploymentType | None = None
    monthly_income: int | None = None
    loan_type: LoanType | None = None
    amount: int | None = None
    term_months: int | None = None

    @field_validator("employment_type", "loan_type", mode="before")
    @classmethod
    def _blank_is_none(cls, v: Any) -> Any:
        return None if v == "" else v


class CreatedApplicationResponse(Schema):
    id: int
    loan_type: LoanType
    amount: int
    term_months: int
    status: Status


class ApplicationRow(Schema):
    """One row of a list (lookup, history, GET /api/applications)."""

    id: int
    loan_type: LoanType
    amount: int
    term_months: int
    status: Status
    submitted_at: str


class ApplicationListItem(ApplicationRow):
    applicant: str


class ApplicationListResponse(Schema):
    items: list[ApplicationListItem]
    total: int


class ApplicationDetailResponse(Schema):
    """GET /api/applications/{id}. Register masked, phone masked."""

    id: int
    applicant: str
    register_masked: str
    phone: str
    employment_type: EmploymentType
    monthly_income: int
    customer_since: str
    active_loans: int
    overdue_loans: int
    loan_type: LoanType
    amount: int
    term_months: int
    status: Status
    submitted_at: str


class PortfolioResponse(Schema):
    months: list[str]
    disbursed_mln: list[float]
    counts: list[int]
    npl_pct: list[float]
