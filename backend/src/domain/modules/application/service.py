from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import (
    Application,
    ApplicationFilter,
    ApplicationSummary,
    PortfolioStats,
)
from src.domain.shared.codes import EmploymentType, LoanType


@dataclass(kw_only=True, slots=True)
class ApplicationInput:
    """What LoanApplicationForm submits (POST /api/applications)."""

    last_name: str
    first_name: str
    register_no: str
    phone: str
    employment_type: EmploymentType
    monthly_income: int
    loan_type: LoanType
    amount: int
    term_months: int


@dataclass(kw_only=True, slots=True)
class ApplicationDetail:
    application: Application
    applicant: Applicant


class IApplicationService(ABC):
    @abstractmethod
    async def submit(self, data: ApplicationInput) -> Application:
        """Validates, finds or creates the applicant by register, saves, starts progress at data_fetch."""

    @abstractmethod
    async def get(self, application_id: int) -> ApplicationDetail: ...

    @abstractmethod
    async def search(self, flt: ApplicationFilter) -> list[ApplicationSummary]: ...


class IPortfolioService(ABC):
    @abstractmethod
    async def stats(self, months: int = 6) -> PortfolioStats: ...
