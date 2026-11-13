from src.api.schemas.application import ApplicationRow
from src.api.schemas.base import Schema
from src.domain.shared.codes import EmploymentType


class LookupRequest(Schema):
    register_no: str


class LookupApplicant(Schema):
    full_name: str
    register_masked: str
    phone: str
    employment_type: EmploymentType
    monthly_income: int
    customer_since: str
    active_loans: int
    overdue_loans: int


class ApplicantLookupResponse(Schema):
    applicant: LookupApplicant
    applications: list[ApplicationRow]
