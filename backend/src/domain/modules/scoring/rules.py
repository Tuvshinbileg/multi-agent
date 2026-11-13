"""Deterministic credit rules: score, DTI, factors, rule-engine alerts, income cross-check.

A faithful port of the frontend mock (frontend/src/lib/mock/data.ts `mockScore`,
frontend/src/lib/mock/alerts.ts `ruleAlerts`, frontend/src/lib/los/case-questions.ts `incomeChecks`).
Numbers, thresholds, texts and alert ids must stay identical to the TypeScript — change both together.

Protected attributes (age, gender, birth date — and so the register number, which encodes them) are
never read here: the rules only see loan terms, declared income and credit history.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Final

from src.domain.modules.case.entity import Alert
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.scoring.entity import IncomeCheck, ScoreFactor, ScoreResult
from src.domain.modules.statement.entity import StatementAnalysis
from src.domain.shared.codes import (
    DTI_LIMIT,
    INCOME_TOLERANCE,
    LOAN_TYPES,
    SCORE_BANDS,
    Decision,
    InfoSource,
    LoanType,
    RiskLevel,
)
from src.domain.shared.exceptions import ValidationError

PAYMENT_LOAD: Final = 1.12  # interest load on the straight-line payment
SCORE_BASE: Final = 650
SCORE_MIN: Final = 300
SCORE_CEIL: Final = 950
DTI_BONUS: Final = 80
DTI_PENALTY: Final = 120
CLEAN_HISTORY_BONUS: Final = 60
OVERDUE_PENALTY: Final = 90  # per overdue loan
HIGH_INCOME: Final = 2_500_000
HIGH_INCOME_BONUS: Final = 30
DTI_DANGER: Final = 60
ACTIVE_LOANS_WARN: Final = 2
NEW_CUSTOMER_DAYS: Final = 365


@dataclass(kw_only=True, slots=True, frozen=True)
class CreditProfile:
    """What the rules read about one application. No protected attributes by construction."""

    id: int | None  # only alert ids need it
    loan_type: LoanType
    amount: int
    term_months: int
    monthly_income: int
    active_loans: int
    overdue_loans: int
    customer_since: date
    submitted_at: date


# --- JS-compatible helpers -------------------------------------------------------------------


def round_half_up(x: float) -> int:
    """JavaScript `Math.round` (ties go up), unlike Python's banker's `round`."""
    return math.floor(x + 0.5)


def js_number(x: float) -> str:
    """How a JS template literal prints a number: 40 → "40", 13.3 → "13.3"."""
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def format_mnt(value: int) -> str:
    """`formatMNT` in frontend/src/lib/los/domain.ts (Intl mn-MN, no fraction digits)."""
    return f"{round_half_up(value):,}₮"


# --- score -----------------------------------------------------------------------------------


def monthly_payment(amount: int, term_months: int) -> float:
    """Unrounded straight-line payment with the interest load (the score uses it unrounded)."""
    return amount / term_months * PAYMENT_LOAD


def dti_percent(amount: int, term_months: int, monthly_income: int) -> float:
    """Debt-to-income in percent, one decimal: Math.round(payment / income * 1000) / 10."""
    if monthly_income <= 0:
        raise ValidationError({"monthly_income": "Сарын орлого 0-ээс их байна."})
    return round_half_up(monthly_payment(amount, term_months) / monthly_income * 1000) / 10


def risk_level(score: int) -> RiskLevel:
    if score >= SCORE_BANDS["low"]:
        return "low"
    if score >= SCORE_BANDS["medium"]:
        return "medium"
    return "high"


RECOMMENDATION: Final[dict[RiskLevel, Decision]] = {
    "low": "approve",
    "medium": "request_info",
    "high": "reject",
}


def compute_score(p: CreditProfile) -> ScoreResult:
    """`mockScore`: base 650, DTI ±, repayment history ±, income bonus, clamped to 300..950."""
    dti = dti_percent(p.amount, p.term_months, p.monthly_income)
    score = SCORE_BASE
    factors: list[ScoreFactor] = []

    if dti < DTI_LIMIT:
        score += DTI_BONUS
        factors.append(
            ScoreFactor(
                label="Өр/орлогын харьцаа",
                impact="positive",
                detail=f"DTI {js_number(dti)}% (< {DTI_LIMIT}%)",
            )
        )
    else:
        score -= DTI_PENALTY
        factors.append(
            ScoreFactor(
                label="Өр/орлогын харьцаа",
                impact="negative",
                detail=f"DTI {js_number(dti)}% (≥ {DTI_LIMIT}%)",
            )
        )

    if p.overdue_loans == 0:
        score += CLEAN_HISTORY_BONUS
        factors.append(ScoreFactor(label="Төлөлтийн түүх", impact="positive", detail="Хугацаа хэтрэлтгүй"))
    else:
        score -= OVERDUE_PENALTY * p.overdue_loans
        factors.append(
            ScoreFactor(
                label="Төлөлтийн түүх",
                impact="negative",
                detail=f"{p.overdue_loans} зээл хугацаа хэтэрсэн",
            )
        )

    if p.monthly_income >= HIGH_INCOME:
        score += HIGH_INCOME_BONUS
        factors.append(ScoreFactor(label="Орлого", impact="positive", detail="Сарын орлого 2.5 сая₮-өөс дээш"))
    else:
        factors.append(ScoreFactor(label="Орлого", impact="negative", detail="Сарын орлого 2.5 сая₮-өөс бага"))

    score = max(SCORE_MIN, min(SCORE_CEIL, score))
    level = risk_level(score)
    return ScoreResult(score=score, risk_level=level, dti=dti, factors=factors, recommendation=RECOMMENDATION[level])


# --- rule-engine alerts ----------------------------------------------------------------------


def rule_alerts(p: CreditProfile) -> list[Alert]:
    """`ruleAlerts`: overdue, high DTI, many active loans, term over product max, new customer."""
    if p.id is None:
        raise ValueError("Rule alerts need a persisted application id.")
    alerts: list[Alert] = []
    dti = dti_percent(p.amount, p.term_months, p.monthly_income)

    if p.overdue_loans > 0:
        alerts.append(
            Alert(
                id=f"rule-overdue-{p.id}",
                severity="danger",
                title=f"{p.overdue_loans} зээл хугацаа хэтэрсэн байна",
                detail="Зээлийн мэдээллийн санд (ЗМС) хугацаа хэтэрсэн зээл бүртгэлтэй.",
                evidence=[f"Идэвхтэй зээл: {p.active_loans}", f"Хугацаа хэтэрсэн: {p.overdue_loans}"],
                source="rule",
                applicant_tab="zms",
            )
        )

    if dti >= DTI_LIMIT:
        alerts.append(
            Alert(
                id=f"rule-dti-{p.id}",
                severity="danger" if dti >= DTI_DANGER else "warning",
                title=f"Өр/орлогын харьцаа өндөр: DTI {js_number(dti)}%",
                detail=f"Босго {DTI_LIMIT}%. Сарын төлбөр орлогод хэт их ногдож байна.",
                evidence=[
                    f"Сарын төлбөр ≈ {format_mnt(round_half_up(monthly_payment(p.amount, p.term_months)))}",
                    f"Сарын орлого: {format_mnt(p.monthly_income)}",
                ],
                source="rule",
            )
        )

    if p.active_loans >= ACTIVE_LOANS_WARN:
        alerts.append(
            Alert(
                id=f"rule-active-{p.id}",
                severity="warning",
                title=f"{p.active_loans} идэвхтэй зээлтэй",
                detail="Нийт өрийн ачааллыг ЗМС-ээс шалгана уу.",
                source="rule",
                applicant_tab="zms",
            )
        )

    max_term = int(LOAN_TYPES[p.loan_type]["max_term"])
    if p.term_months > max_term:
        alerts.append(
            Alert(
                id=f"rule-term-{p.id}",
                severity="warning",
                title="Хугацаа бүтээгдэхүүний дээд хязгаараас хэтэрсэн",
                evidence=[f"Хүссэн: {p.term_months} сар", f"Дээд хязгаар: {max_term} сар"],
                source="rule",
            )
        )

    if (p.submitted_at - p.customer_since).days < NEW_CUSTOMER_DAYS:
        alerts.append(
            Alert(
                id=f"rule-tenure-{p.id}",
                severity="info",
                title="Шинэ харилцагч (1 жилээс бага)",
                evidence=[f"Харилцагч болсон: {p.customer_since.isoformat()}"],
                source="rule",
            )
        )

    return alerts


# --- income cross-check ----------------------------------------------------------------------


def income_checks(
    declared: int,
    statements: list[StatementAnalysis],
    info: Mapping[InfoSource, InfoFetchResult],
) -> list[IncomeCheck]:
    """`incomeChecks`: declared income against the latest statement's salary and ХУР (НДШ)."""

    def short(v: int | None) -> bool:
        return v is not None and v < declared * (1 - INCOME_TOLERANCE)

    salary = statements[0].salary if statements else None
    from_statement = salary.amount if salary else None
    khur_result = info.get("khur")
    khur = khur_result.income if khur_result else None
    return [
        IncomeCheck(key="statement", label="Хуулгын цалин", value=from_statement, short=short(from_statement)),
        IncomeCheck(key="khur", label="ХУР (НДШ)", value=khur, short=short(khur)),
    ]
