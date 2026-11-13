import math
from dataclasses import dataclass, field
from datetime import date

from src.domain.shared.codes import (
    AMOUNT_MAX,
    AMOUNT_MIN,
    LOAN_TYPES,
    TERM_MIN,
    EmploymentType,
    LoanType,
    Status,
)
from src.domain.shared.exceptions import ValidationError

# Scoring model's interest load on the straight-line payment (same rule as the frontend mock).
PAYMENT_LOAD = 1.12


@dataclass(kw_only=True, slots=True)
class Application:
    id: int | None
    applicant_id: int
    loan_type: LoanType
    amount: int
    term_months: int
    status: Status = "new"
    submitted_at: date = field(default_factory=date.today)
    # Declared on the form at submission time (the applicant's profile may change later).
    employment_type: EmploymentType
    monthly_income: int

    def validate(self) -> None:
        errors: dict[str, str] = {}
        if not AMOUNT_MIN <= self.amount <= AMOUNT_MAX:
            errors["amount"] = f"Дүн {AMOUNT_MIN:,}₮ – {AMOUNT_MAX:,}₮ хооронд байна."
        max_term = int(LOAN_TYPES[self.loan_type]["max_term"])
        if not TERM_MIN <= self.term_months <= max_term:
            errors["term_months"] = f"Хугацаа {TERM_MIN}–{max_term} сар байна."
        if self.monthly_income <= 0:
            errors["monthly_income"] = "Сарын орлого 0-ээс их байна."
        if errors:
            raise ValidationError(errors)

    @property
    def monthly_payment(self) -> int:
        return math.floor(self.amount / self.term_months * PAYMENT_LOAD + 0.5)  # JS Math.round

    def dti(self, income: int | None = None) -> float:
        """Debt-to-income in percent against the declared income, or a verified one."""
        base = income or self.monthly_income
        # Same as the frontend: unrounded payment, Math.round(x * 1000) / 10.
        return math.floor(self.amount / self.term_months * PAYMENT_LOAD / base * 1000 + 0.5) / 10


@dataclass(kw_only=True, slots=True)
class ApplicationSummary:
    """A row of an application list (with the applicant's name, never the register)."""

    id: int
    applicant_id: int
    applicant_name: str
    loan_type: LoanType
    amount: int
    term_months: int
    status: Status
    submitted_at: date


@dataclass(kw_only=True, slots=True)
class ApplicationFilter:
    status: list[Status] | None = None
    loan_type: list[LoanType] | None = None
    submitted_from: date | None = None
    submitted_to: date | None = None
    query: str | None = None  # applicant name or "#id"
    limit: int = 100
    offset: int = 0


@dataclass(kw_only=True, slots=True)
class PortfolioStats:
    months: list[str]
    disbursed_mln: list[float]
    counts: list[int]
    npl_pct: list[float]
