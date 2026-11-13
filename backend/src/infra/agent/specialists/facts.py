"""Case evidence gathered once per specialist run, and the model-safe payloads built from it.

Every number in a payload is computed by code (ScoringService). Payloads hold no name, phone nor the info subject
by construction, and go through `sanitize()` (protected attributes dropped, full registers masked) before use.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from src.domain.modules.agents.policy_rules import PolicyFacts
from src.domain.modules.agents.privacy import numbers_in
from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationSummary
from src.domain.modules.application.service import IApplicationService
from src.domain.modules.case.entity import Alert, Assessment
from src.domain.modules.case.service import ICaseService
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.scoring.entity import IncomeCheck, ScoreResult
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.entity import StatementAnalysis
from src.domain.modules.statement.service import IStatementService
from src.domain.shared.codes import BANKS, DECISIONS, DTI_LIMIT, EMPLOYMENT_TYPES, LOAN_TYPES, InfoSource
from src.domain.shared.exceptions import NotFoundError

# A2's stripper (lead moves it to a shared module at merge).
from src.domain.shared.protected import sanitize


@dataclass(kw_only=True, slots=True)
class CaseServices:
    """Read-only services a specialist needs (domain interfaces; the Container provides implementations)."""

    applications: IApplicationService
    cases: ICaseService
    statements: IStatementService
    scoring: IScoringService


@dataclass(kw_only=True, slots=True)
class CaseFacts:
    application_id: int
    application: Application
    applicant: Applicant
    history: list[ApplicationSummary]
    info: dict[InfoSource, InfoFetchResult]
    statements: list[StatementAnalysis]
    alerts: list[Alert]
    assessment: Assessment | None
    score: ScoreResult
    income_checks: list[IncomeCheck] = field(default_factory=list)

    def policy_facts(self) -> PolicyFacts:
        return PolicyFacts(
            application=self.application,
            applicant=self.applicant,
            score=self.score,
            alerts=self.alerts,
            income_checks=self.income_checks,
            assessed=self.assessment is not None,
            recommendation=self.assessment.recommendation if self.assessment else None,
        )


async def load_case_facts(s: CaseServices, application_id: int, *, with_assessment: bool = True) -> CaseFacts:
    """Sequential on purpose: the services may share one request-scoped DB session."""
    detail = await s.applications.get(application_id)
    case_applicant = await s.cases.applicant(application_id)
    statements = await s.statements.list_for_case(application_id)
    alerts = await s.cases.alerts(application_id)
    assessment: Assessment | None = None
    if with_assessment:
        try:
            assessment = await s.cases.assessment(application_id)
        except NotFoundError:
            assessment = None
    application, applicant = detail.application, detail.applicant
    return CaseFacts(
        application_id=application_id,
        application=application,
        applicant=applicant,
        history=[h for h in case_applicant.history if h.id != application_id],
        info=dict(case_applicant.info),
        statements=statements,
        alerts=alerts,
        assessment=assessment,
        score=s.scoring.score(application, applicant),
        income_checks=s.scoring.income_checks(application.monthly_income, statements, case_applicant.info),
    )


# --- payload pieces ----------------------------------------------------------------------------


def application_json(a: Application) -> dict[str, Any]:
    return {
        "id": a.id,
        "loan_type": LOAN_TYPES[a.loan_type]["label"],
        "amount": a.amount,
        "term_months": a.term_months,
        "max_term_months": LOAN_TYPES[a.loan_type]["max_term"],
        "monthly_payment": a.monthly_payment,
        "declared_monthly_income": a.monthly_income,
        "employment_type": EMPLOYMENT_TYPES[a.employment_type],
        "submitted_at": a.submitted_at.isoformat(),
    }


def applicant_json(p: Applicant) -> dict[str, Any]:
    """Credit history only: no name, register, phone."""
    return {
        "customer_since": p.customer_since.isoformat(),
        "active_loans": p.active_loans,
        "overdue_loans": p.overdue_loans,
    }


def score_json(sc: ScoreResult) -> dict[str, Any]:
    return {
        "score": sc.score,
        "risk_level": sc.risk_level,
        "dti": sc.dti,
        "dti_limit": DTI_LIMIT,
        "recommendation": sc.recommendation,
        "recommendation_label": DECISIONS[sc.recommendation],
        "factors": [{"label": f.label, "impact": f.impact, "detail": f.detail} for f in sc.factors],
    }


def income_json(declared: int, checks: list[IncomeCheck]) -> dict[str, Any]:
    return {
        "declared": declared,
        "checks": [{"source": c.label, "value": c.value, "short": c.short} for c in checks],
    }


def alert_json(a: Alert) -> dict[str, Any]:
    return {
        "severity": a.severity,
        "title": a.title,
        "detail": a.detail,
        "evidence": a.evidence,
        "source": a.source,
        "resolution": a.resolution.action if a.resolution else None,
    }


def history_json(h: ApplicationSummary) -> dict[str, Any]:
    return {
        "id": h.id,
        "loan_type": LOAN_TYPES[h.loan_type]["label"],
        "amount": h.amount,
        "term_months": h.term_months,
        "status": h.status,
        "submitted_at": h.submitted_at.isoformat(),
    }


def info_json(info: InfoFetchResult) -> dict[str, Any]:
    """An ЗМС / ХУР pull without its subject (name, register); sanitize() drops protected items / columns."""
    return {
        "source": info.source,
        "fetched_at": info.fetched_at,
        "summary": [{"label": i.label, "value": i.value, "tone": i.tone} for i in info.summary],
        "sections": [{"title": s.title, "columns": s.columns, "rows": s.rows, "empty": s.empty} for s in info.sections],
        "income": info.income,
    }


def statement_json(st: StatementAnalysis) -> dict[str, Any]:
    """Aggregates and flags only, never the transaction lines."""
    return {
        "id": st.id,
        "bank": BANKS[st.bank],
        "period_from": st.period_from,
        "period_to": st.period_to,
        "avg_inflow": st.avg_inflow,
        "avg_outflow": st.avg_outflow,
        "avg_balance": st.avg_balance,
        "salary": st.salary.amount if st.salary else None,
        "loan_payments": st.loan_payments,
        "transaction_count": st.transaction_count,
        "monthly": [{"month": m.month, "inflow": m.inflow, "outflow": m.outflow} for m in st.monthly],
        "min_balance": min((b.balance for b in st.balance_trend), default=None),
        "outflow_by_category": [{"category": c.category, "amount": c.amount} for c in st.outflow_by_category],
        "inflow_by_source": [{"source": s.source, "amount": s.amount} for s in st.inflow_by_source],
        "flags": [{"label": f.label, "tone": f.tone, "lines": len(f.transaction_ids or [])} for f in st.flags],
    }


def safe(payload: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = sanitize(payload)
    return out


def credit_payload(f: CaseFacts) -> dict[str, Any]:
    return safe(
        {
            "application": application_json(f.application),
            "applicant": applicant_json(f.applicant),
            "history": [history_json(h) for h in f.history],
            "score": score_json(f.score),
            "income": income_json(f.application.monthly_income, f.income_checks),
            "alerts": [alert_json(a) for a in f.alerts],
            "sources": {k: info_json(v) for k, v in f.info.items()},
            "statements": [statement_json(st) for st in f.statements],
        }
    )


NO_DATA = "мэдээлэл алга"


def _no_nulls(value: Any) -> Any:
    """null → «мэдээлэл алга»: models otherwise copy "null" into officer-facing Mongolian text."""
    if value is None:
        return NO_DATA
    if isinstance(value, dict):
        return {k: _no_nulls(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_no_nulls(v) for v in value]
    return value


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(_no_nulls(payload), ensure_ascii=False, default=str)


def allowed_numbers(payload: dict[str, Any]) -> set[float]:
    """Every number the model may cite: those in the facts it was given."""
    return numbers_in(dumps(payload))
