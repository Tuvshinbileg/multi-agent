from abc import ABC, abstractmethod

from src.domain.modules.agents.entity import (
    Advice,
    AdviceRequest,
    ClarificationDraft,
    CreditAnalysis,
    EvidenceFindings,
    PolicyCheck,
)
from src.domain.shared.codes import AdviceKind, Decision


class ICreditAnalyst(ABC):
    @abstractmethod
    async def run(self, application_id: int) -> tuple[CreditAnalysis, PolicyCheck]:
        """The analysis and Policy Guard's verdict on its recommendation (also in analysis.alerts as
        `agent-policy-{id}` when not `pass`)."""

    async def analyze(self, application_id: int) -> CreditAnalysis:
        analysis, _ = await self.run(application_id)
        return analysis


class IEvidenceAnalyst(ABC):
    @abstractmethod
    async def analyze(self, kind: AdviceKind, application_id: int) -> EvidenceFindings: ...


class IEvidenceFollowUp(ABC):
    """Background Evidence Analyst run after new evidence lands on a case (ЗМС/ХУР pull, analyzed statement):
    its alerts are raised on the case, where the officer sees them when opening it (docs/agent-design.md §3)."""

    @abstractmethod
    async def run(self, application_id: int, kind: AdviceKind) -> None:
        """Never raises: a failure is logged and dropped (the request that triggered it has already answered)."""


class IClarificationDrafter(ABC):
    @abstractmethod
    async def draft(self, application_id: int) -> ClarificationDraft: ...


class IPolicyGuard(ABC):
    @abstractmethod
    async def check(self, application_id: int, decision: Decision | None = None) -> PolicyCheck: ...


class IAdviceService(ABC):
    @abstractmethod
    async def advise(self, request: AdviceRequest) -> Advice: ...
