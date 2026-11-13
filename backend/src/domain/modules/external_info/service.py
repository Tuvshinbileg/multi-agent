from abc import ABC, abstractmethod

from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.shared.codes import InfoSource
from src.domain.shared.register import RegisterNo


class IExternalInfoAdapter(ABC):
    """One per source (infra/adapters/zms, infra/adapters/khur): MockAdapter now, HttpAdapter later."""

    source: InfoSource

    @abstractmethod
    async def fetch(self, register: RegisterNo) -> InfoFetchResult | None:
        """None when the source has no record. Raises ExternalServiceError on failure / timeout."""


class IInfoService(ABC):
    @abstractmethod
    async def fetch(self, source: InfoSource, register_no: str, application_id: int | None = None) -> InfoFetchResult:
        """Officer-typed register (InfoFetch). Saved on the case when the register is its applicant's."""

    @abstractmethod
    async def fetch_for_case(self, application_id: int, source: InfoSource) -> InfoFetchResult:
        """Register taken from the case server-side; result saved on the case."""
