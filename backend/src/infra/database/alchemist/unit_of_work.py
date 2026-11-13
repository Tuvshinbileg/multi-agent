"""SQLAlchemy unit of work: one session (= one transaction) with every repository bound to it."""

from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.domain.shared.unit_of_work import IUnitOfWork
from src.infra.database.alchemist.modules.applicant.repository import ApplicantRepository
from src.infra.database.alchemist.modules.application.repository import ApplicationRepository
from src.infra.database.alchemist.modules.case.repository import (
    AlertRepository,
    AssessmentRepository,
    AuditLogRepository,
    InfoPullRepository,
    ProgressRepository,
)
from src.infra.database.alchemist.modules.statement.repository import StatementRepository


class SqlAlchemyUnitOfWork(IUnitOfWork):
    """Each `async with` opens a fresh session; leaving the block without commit() rolls back.

    Not re-entrant: don't nest `async with` on the same instance. One instance can be reused for
    consecutive blocks (a service may open several short transactions).

    Container:
        unit_of_work = providers.Factory(
            SqlAlchemyUnitOfWork, session_factory=database.provided.session_factory
        )
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    @property
    def session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError("unit of work used outside `async with`")
        return self._session

    async def __aenter__(self) -> Self:
        if self._session is not None:
            raise RuntimeError("unit of work is not re-entrant")
        s = self._session = self._session_factory()
        self.applicants = ApplicantRepository(s)
        self.applications = ApplicationRepository(s)
        self.progress = ProgressRepository(s)
        self.alerts = AlertRepository(s)
        self.assessments = AssessmentRepository(s)
        self.info_pulls = InfoPullRepository(s)
        self.statements = StatementRepository(s)
        self.audit = AuditLogRepository(s)
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        session, self._session = self.session, None
        try:
            await session.rollback()  # no-op after commit(); discards anything uncommitted
        finally:
            await session.close()

    async def commit(self) -> None:
        await self.session.commit()

    async def rollback(self) -> None:
        await self.session.rollback()
