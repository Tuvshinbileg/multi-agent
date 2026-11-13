from abc import ABC, abstractmethod

from src.domain.modules.statement.entity import DocFocus, ParsedStatement, StatementAnalysis, Transaction
from src.domain.shared.codes import Bank


class IStatementParser(ABC):
    """One per bank PDF layout (infra/adapters/statement_parsers)."""

    bank: Bank

    @abstractmethod
    def parse(self, pdf: bytes) -> ParsedStatement:
        """Raises ValidationError({"file": ...}) when the PDF isn't this bank's statement."""


class IStatementService(ABC):
    @abstractmethod
    async def analyze(
        self, *, bank: Bank, file_name: str, pdf: bytes, application_id: int | None = None
    ) -> StatementAnalysis:
        """Parse, categorise, aggregate, flag.

        Saved on the case (and its alerts raised) when application_id is known.
        """

    @abstractmethod
    async def list_for_case(self, application_id: int) -> list[StatementAnalysis]: ...

    @abstractmethod
    async def transactions(self, application_id: int, focus: DocFocus) -> list[Transaction]:
        """Lines matching a focus, for the viewer. Agents get counts, not these lines."""
