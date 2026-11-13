"""Transaction boundary. Services commit through it; repositories never commit (skill rule)."""

from abc import ABC, abstractmethod
from types import TracebackType
from typing import Self

from src.domain.modules.applicant.repository import IApplicantRepository
from src.domain.modules.application.repository import IApplicationRepository
from src.domain.modules.case.repository import (
    IAlertRepository,
    IAssessmentRepository,
    IAuditLogRepository,
    IInfoPullRepository,
    IProgressRepository,
)
from src.domain.modules.statement.repository import IStatementRepository


class IUnitOfWork(ABC):
    """One database transaction with every repository bound to it.

    Usage in a service:
        async with self._uow as uow:
            app = await uow.applications.get(id)
            ...
            await uow.commit()
    Leaving the block without commit() rolls back.
    """

    applicants: IApplicantRepository
    applications: IApplicationRepository
    progress: IProgressRepository
    alerts: IAlertRepository
    assessments: IAssessmentRepository
    info_pulls: IInfoPullRepository
    statements: IStatementRepository
    audit: IAuditLogRepository

    @abstractmethod
    async def __aenter__(self) -> Self: ...

    @abstractmethod
    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None: ...

    @abstractmethod
    async def commit(self) -> None: ...

    @abstractmethod
    async def rollback(self) -> None: ...
