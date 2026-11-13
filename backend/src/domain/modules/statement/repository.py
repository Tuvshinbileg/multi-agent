from abc import ABC, abstractmethod

from src.domain.modules.statement.entity import StatementAnalysis


class IStatementRepository(ABC):
    @abstractmethod
    async def save(self, analysis: StatementAnalysis) -> StatementAnalysis: ...

    @abstractmethod
    async def get(self, statement_id: str) -> StatementAnalysis | None: ...

    @abstractmethod
    async def list_for_case(self, application_id: int) -> list[StatementAnalysis]:
        """Newest first, with transactions."""
