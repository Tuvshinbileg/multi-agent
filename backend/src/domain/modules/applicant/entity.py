from dataclasses import dataclass
from datetime import date

from src.domain.shared.codes import EmploymentType


@dataclass(kw_only=True, slots=True)
class Applicant:
    """A borrower. Holds only the masked register; the encrypted one stays in the repository."""

    id: int | None
    last_name: str
    first_name: str
    register_masked: str
    phone: str
    employment_type: EmploymentType
    monthly_income: int
    customer_since: date
    active_loans: int = 0
    overdue_loans: int = 0

    @property
    def full_name(self) -> str:
        return f"{self.last_name} {self.first_name}"

    @property
    def phone_masked(self) -> str:
        return f"{self.phone[:4]}****" if len(self.phone) >= 8 else self.phone
