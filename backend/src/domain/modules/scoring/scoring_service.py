from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application
from src.domain.modules.case.entity import Alert
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.scoring import rules
from src.domain.modules.scoring.entity import IncomeCheck, ScoreResult
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.entity import StatementAnalysis
from src.domain.shared.codes import InfoSource


def credit_profile(application: Application, applicant: Applicant) -> rules.CreditProfile:
    """The rule inputs: loan terms and income as declared on the form, credit history from the applicant.

    Only these fields reach the rules; nothing protected (age, gender, birth date, register) does.
    """
    return rules.CreditProfile(
        id=application.id,
        loan_type=application.loan_type,
        amount=application.amount,
        term_months=application.term_months,
        monthly_income=application.monthly_income,
        active_loans=applicant.active_loans,
        overdue_loans=applicant.overdue_loans,
        customer_since=applicant.customer_since,
        submitted_at=application.submitted_at,
    )


class ScoringService(IScoringService):
    """Pure, stateless rules. No I/O, no dependencies."""

    def score(self, application: Application, applicant: Applicant) -> ScoreResult:
        return rules.compute_score(credit_profile(application, applicant))

    def rule_alerts(self, application: Application, applicant: Applicant) -> list[Alert]:
        """Rule-engine alerts for a case (ids like "rule-overdue-1040")."""
        return rules.rule_alerts(credit_profile(application, applicant))

    def income_checks(
        self,
        declared: int,
        statements: list[StatementAnalysis],
        info: dict[InfoSource, InfoFetchResult],
    ) -> list[IncomeCheck]:
        return rules.income_checks(declared, statements, info)
