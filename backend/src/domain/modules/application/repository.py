from abc import ABC, abstractmethod

from src.domain.modules.application.entity import (
    Application,
    ApplicationFilter,
    ApplicationSummary,
    PortfolioStats,
)
from src.domain.shared.codes import Status


class IApplicationRepository(ABC):
    @abstractmethod
    async def get(self, application_id: int) -> Application | None: ...

    @abstractmethod
    async def search(self, flt: ApplicationFilter) -> list[ApplicationSummary]: ...

    @abstractmethod
    async def list_for_applicant(self, applicant_id: int, *, exclude_id: int | None = None) -> list[ApplicationSummary]:
        """Newest first."""

    @abstractmethod
    async def create(self, application: Application) -> Application: ...

    @abstractmethod
    async def set_status(self, application_id: int, status: Status) -> None: ...

    @abstractmethod
    async def portfolio(self, months: int = 6) -> PortfolioStats: ...
