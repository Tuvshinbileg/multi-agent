from abc import ABC, abstractmethod

from src.domain.modules.case.entity import Alert, Assessment, AuditEntry, CaseProgress
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.shared.codes import InfoSource


class IProgressRepository(ABC):
    @abstractmethod
    async def get(self, application_id: int) -> CaseProgress | None: ...

    @abstractmethod
    async def save(self, progress: CaseProgress) -> None:
        """Replaces the case's events with progress.events."""


class IAlertRepository(ABC):
    @abstractmethod
    async def list_for_case(self, application_id: int) -> list[Alert]: ...

    @abstractmethod
    async def add_many(self, application_id: int, alerts: list[Alert]) -> list[Alert]:
        """Adds alerts whose id is new on the case; returns the ones added."""

    @abstractmethod
    async def update_many(self, application_id: int, alerts: list[Alert]) -> None:
        """Overwrites the content (severity, title, detail, evidence, focus, applicant_tab) of alerts already on the
        case, matched by id; ids not on the case are ignored. Source, raise order and resolutions are kept."""

    @abstractmethod
    async def save_resolution(self, application_id: int, alert: Alert) -> None: ...


class IAssessmentRepository(ABC):
    @abstractmethod
    async def latest(self, application_id: int) -> Assessment | None: ...

    @abstractmethod
    async def save(self, assessment: Assessment) -> Assessment:
        """Adds a new evaluation; older ones are kept for audit."""

    @abstractmethod
    async def update_decision(self, assessment: Assessment) -> None: ...


class IInfoPullRepository(ABC):
    @abstractmethod
    async def latest_for_case(self, application_id: int) -> dict[InfoSource, InfoFetchResult]: ...

    @abstractmethod
    async def save(self, application_id: int, result: InfoFetchResult) -> None: ...


class IAuditLogRepository(ABC):
    @abstractmethod
    async def add(self, entry: AuditEntry) -> None: ...
