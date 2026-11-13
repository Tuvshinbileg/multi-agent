from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.domain.modules.application.entity import ApplicationSummary
from src.domain.modules.case.entity import Alert, Assessment, CaseProgress
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.shared.codes import AlertAction, Decision, InfoSource


@dataclass(kw_only=True, slots=True)
class CaseApplicant:
    application_id: int
    history: list[ApplicationSummary]  # the applicant's other applications, newest first
    info: dict[InfoSource, InfoFetchResult]


@dataclass(kw_only=True, slots=True)
class DecisionOutcome:
    assessment: Assessment | None
    progress: CaseProgress


class ICaseService(ABC):
    @abstractmethod
    async def progress(self, application_id: int) -> CaseProgress: ...

    @abstractmethod
    async def alerts(self, application_id: int) -> list[Alert]: ...

    @abstractmethod
    async def raise_alerts(self, application_id: int, alerts: list[Alert]) -> list[Alert]:
        """Adds alerts new on the case and refreshes the content of re-raised ones (same stable id, e.g.
        `agent-score-{id}`). Returns the alerts that changed on the case (added or updated), in input order;
        unchanged re-raises are left out. An updated alert comes back with its stored resolution: a resolved alert
        stays resolved even when its severity rises (the escalation is audited, the officer sees the new
        severity)."""

    @abstractmethod
    async def resolve_alert(self, application_id: int, alert: Alert, action: AlertAction, reason: str) -> Alert:
        """The alert comes with the request so an agent alert not saved yet can still be resolved (audit)."""

    @abstractmethod
    async def assessment(self, application_id: int) -> Assessment:
        """Raises NotFoundError when the case was never evaluated."""

    @abstractmethod
    async def save_assessment(self, assessment: Assessment) -> Assessment:
        """Stamps the basis (statement_ids, alert_ids, info_fetched) from what is on the case now."""

    @abstractmethod
    async def applicant(self, application_id: int) -> CaseApplicant: ...

    @abstractmethod
    async def record_decision(
        self, application_id: int, decision: Decision, comment: str | None = None
    ) -> DecisionOutcome:
        """Human decision from DecisionPanel: progress step, application status, assessment, audit."""
