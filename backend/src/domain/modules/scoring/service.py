from abc import ABC, abstractmethod

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application
from src.domain.modules.case.entity import Alert
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.scoring.entity import IncomeCheck, ScoreResult
from src.domain.modules.statement.entity import StatementAnalysis
from src.domain.shared.codes import InfoSource


class IScoringService(ABC):
    """Pure rules (score, DTI, income cross-check). Implemented in domain/modules/scoring by A5."""

    @abstractmethod
    def score(self, application: Application, applicant: Applicant) -> ScoreResult: ...

    @abstractmethod
    def income_checks(
        self,
        declared: int,
        statements: list[StatementAnalysis],
        info: dict[InfoSource, InfoFetchResult],
    ) -> list[IncomeCheck]: ...

    @abstractmethod
    def rule_alerts(self, application: Application, applicant: Applicant) -> list[Alert]:
        """Rule-engine alerts (overdue, DTI, active loans, term, tenure); ids are stable per application."""
