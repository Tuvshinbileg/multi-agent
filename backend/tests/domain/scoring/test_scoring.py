"""Scoring rules pinned against the frontend mock.

`expected_ts.json` is the output of the TypeScript itself (`mockScore` and `ruleAlerts` run with `npx tsx`
over every application in frontend/src/lib/mock/data.ts plus synthetic edge cases), so a drift on either
side shows up here.
"""

import json
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application
from src.domain.modules.case.entity import Alert
from src.domain.modules.external_info.entity import InfoFetchResult, InfoSubject
from src.domain.modules.scoring import rules
from src.domain.modules.scoring.scoring_service import ScoringService, credit_profile
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.entity import Salary, StatementAnalysis
from src.domain.shared.exceptions import ValidationError

EXPECTED: dict[str, Any] = json.loads((Path(__file__).parent / "expected_ts.json").read_text(encoding="utf-8"))

# APPLICATIONS in frontend/src/lib/mock/data.ts (names/registers left out: the rules never read them).
# id, employment, monthlyIncome, customerSince, activeLoans, overdueLoans, loanType, amount, termMonths, submittedAt
FIXTURES: list[tuple[Any, ...]] = [
    (1023, "salaried", 2_800_000, "2021-04-12", 1, 0, "consumer", 8_000_000, 24, "2026-10-21"),
    (1031, "business_owner", 6_500_000, "2019-08-03", 2, 0, "business", 45_000_000, 36, "2026-10-20"),
    (1036, "salaried", 1_900_000, "2023-01-17", 0, 0, "salary", 3_500_000, 12, "2026-10-22"),
    (1040, "self_employed", 2_200_000, "2022-06-29", 1, 1, "auto", 32_000_000, 48, "2026-10-22"),
    (1044, "salaried", 4_100_000, "2020-11-05", 0, 0, "mortgage", 180_000_000, 240, "2026-10-23"),
    (1047, "pensioner", 950_000, "2015-02-14", 1, 0, "consumer", 2_000_000, 18, "2026-10-23"),
    (1018, "salaried", 3_300_000, "2018-09-21", 1, 0, "consumer", 6_000_000, 24, "2026-10-15"),
    (958, "salaried", 2_400_000, "2021-04-12", 1, 0, "salary", 4_000_000, 12, "2025-11-03"),
    (1012, "self_employed", 1_400_000, "2024-03-02", 2, 2, "auto", 28_000_000, 60, "2026-10-10"),
]


def build(row: tuple[Any, ...]) -> tuple[Application, Applicant]:
    app_id, emp, income, since, active, overdue, loan_type, amount, term, submitted = row
    applicant = Applicant(
        id=7,
        last_name="Овог",
        first_name="Нэр",
        register_masked="УБ****12",
        phone="99112233",
        employment_type=emp,
        monthly_income=income,
        customer_since=date.fromisoformat(since),
        active_loans=active,
        overdue_loans=overdue,
    )
    application = Application(
        id=app_id,
        applicant_id=7,
        loan_type=loan_type,
        amount=amount,
        term_months=term,
        submitted_at=date.fromisoformat(submitted),
        employment_type=emp,
        monthly_income=income,
    )
    return application, applicant


def ts_score(result: Any) -> dict[str, Any]:
    """ScoreResult in the mock's camelCase shape."""
    d = asdict(result)
    return {
        "score": d["score"],
        "riskLevel": d["risk_level"],
        "dti": d["dti"],
        "factors": d["factors"],
        "recommendation": d["recommendation"],
    }


def ts_alert(a: Alert) -> dict[str, Any]:
    """Alert in the SmartAlert shape (unset optional fields omitted, as JSON.stringify does)."""
    d: dict[str, Any] = {"id": a.id, "severity": a.severity, "title": a.title}
    if a.detail is not None:
        d["detail"] = a.detail
    if a.evidence:
        d["evidence"] = a.evidence
    d["source"] = a.source
    if a.applicant_tab is not None:
        d["applicant_tab"] = a.applicant_tab
    assert a.focus is None and a.resolution is None
    return d


service = ScoringService()


def test_implements_interface() -> None:
    assert isinstance(service, IScoringService)


@pytest.mark.parametrize("row", FIXTURES, ids=lambda r: str(r[0]))
def test_fixture_score_matches_ts(row: tuple[Any, ...]) -> None:
    application, applicant = build(row)
    assert ts_score(service.score(application, applicant)) == EXPECTED["fixtures"][str(row[0])]["score"]


@pytest.mark.parametrize("row", FIXTURES, ids=lambda r: str(r[0]))
def test_fixture_alerts_match_ts(row: tuple[Any, ...]) -> None:
    application, applicant = build(row)
    alerts = [ts_alert(a) for a in service.rule_alerts(application, applicant)]
    assert alerts == EXPECTED["fixtures"][str(row[0])]["alerts"]


# Explicit pins (readable copy of the JSON for the fixtures): id → score, risk, dti, recommendation, alert ids.
PINS = {
    1023: (820, "low", 13.3, "approve", []),
    1031: (820, "low", 21.5, "approve", ["rule-active-1031"]),
    1036: (790, "low", 17.2, "approve", []),
    1040: (640, "medium", 33.9, "request_info", ["rule-overdue-1040"]),
    1044: (820, "low", 20.5, "approve", []),
    1047: (790, "low", 13.1, "approve", []),
    1018: (820, "low", 8.5, "approve", []),
    958: (790, "low", 15.6, "approve", []),
    1012: (550, "medium", 37.3, "request_info", ["rule-overdue-1012", "rule-active-1012"]),
}


@pytest.mark.parametrize("row", FIXTURES, ids=lambda r: str(r[0]))
def test_fixture_pins(row: tuple[Any, ...]) -> None:
    application, applicant = build(row)
    r = service.score(application, applicant)
    ids = [a.id for a in service.rule_alerts(application, applicant)]
    assert (r.score, r.risk_level, r.dti, r.recommendation, ids) == PINS[row[0]]


def synthetic(case: dict[str, Any]) -> tuple[Application, Applicant]:
    """FIXTURES[0] (1023) with the TS overrides applied, as the dump script did."""
    application, applicant = build(FIXTURES[0])
    inp = case["input"]
    application = replace(
        application,
        id=inp["id"],
        amount=inp.get("amount", application.amount),
        term_months=inp.get("termMonths", application.term_months),
        monthly_income=inp.get("monthlyIncome", application.monthly_income),
        loan_type=inp.get("loanType", application.loan_type),
        submitted_at=date.fromisoformat(inp.get("submittedAt", application.submitted_at.isoformat())),
    )
    applicant = replace(
        applicant,
        active_loans=inp.get("activeLoans", applicant.active_loans),
        overdue_loans=inp.get("overdueLoans", applicant.overdue_loans),
        customer_since=date.fromisoformat(inp.get("customerSince", applicant.customer_since.isoformat())),
    )
    return application, applicant


@pytest.mark.parametrize("case", EXPECTED["synthetic"], ids=lambda c: f"syn-{c['input']['id']}")
def test_synthetic_edges_match_ts(case: dict[str, Any]) -> None:
    """High/danger DTI, DTI exactly 40, clamping to 300, term over max, tenure 364 vs 365 days."""
    application, applicant = synthetic(case)
    assert ts_score(service.score(application, applicant)) == case["score"]
    assert [ts_alert(a) for a in service.rule_alerts(application, applicant)] == case["alerts"]


def test_score_ignores_protected_and_identity_fields() -> None:
    application, applicant = build(FIXTURES[3])
    other = replace(applicant, last_name="Өөр", first_name="Хүн", register_masked="ЧД****47", phone="88050000")
    assert service.score(application, applicant) == service.score(application, other)
    assert set(rules.CreditProfile.__dataclass_fields__) == {
        "id",
        "loan_type",
        "amount",
        "term_months",
        "monthly_income",
        "active_loans",
        "overdue_loans",
        "customer_since",
        "submitted_at",
    }


def test_score_uses_declared_income_on_the_application() -> None:
    application, applicant = build(FIXTURES[0])
    applicant = replace(applicant, monthly_income=100)  # profile changed later; the form's figure counts
    assert service.score(application, applicant).dti == 13.3


def test_unsaved_application_scores_but_has_no_alerts() -> None:
    application, applicant = build(FIXTURES[0])
    application = replace(application, id=None)
    assert service.score(application, applicant).score == 820
    with pytest.raises(ValueError):
        service.rule_alerts(application, applicant)


def test_zero_income_is_a_validation_error() -> None:
    with pytest.raises(ValidationError) as exc:
        rules.dti_percent(1_000_000, 12, 0)
    assert "monthly_income" in exc.value.errors


@pytest.mark.parametrize(
    ("score", "level", "rec"),
    [
        (700, "low", "approve"),
        (699, "medium", "request_info"),
        (550, "medium", "request_info"),
        (549, "high", "reject"),
    ],
)
def test_bands(score: int, level: str, rec: str) -> None:
    assert rules.risk_level(score) == level
    assert rules.RECOMMENDATION[rules.risk_level(score)] == rec


@pytest.mark.parametrize(("x", "expected"), [(0.5, 1), (1.5, 2), (2.5, 3), (-0.5, 0), (2.4999, 2)])
def test_round_half_up_is_js_math_round(x: float, expected: int) -> None:
    assert rules.round_half_up(x) == expected


@pytest.mark.parametrize(("x", "expected"), [(40.0, "40"), (13.3, "13.3"), (11200.0, "11200"), (0.1, "0.1")])
def test_js_number(x: float, expected: str) -> None:
    assert rules.js_number(x) == expected


def test_format_mnt() -> None:
    assert rules.format_mnt(1_866_667) == "1,866,667₮"
    assert rules.format_mnt(500) == "500₮"


# --- income_checks (frontend/src/lib/los/case-questions.ts) -------------------------------------


def statement(salary: int | None) -> StatementAnalysis:
    return StatementAnalysis(
        id="s1",
        bank="khan",
        file_name="x.pdf",
        period_from="2026-04-01",
        period_to="2026-09-30",
        avg_inflow=0,
        avg_outflow=0,
        avg_balance=0,
        salary=Salary(employer="ХХК", amount=salary) if salary is not None else None,
        loan_payments=0,
        transaction_count=0,
    )


def khur(income: int | None) -> InfoFetchResult:
    return InfoFetchResult(
        source="khur",
        fetched_at="2026-10-21T10:00:00+08:00",
        subject=InfoSubject(full_name="Овог Нэр", register_masked="УБ****12"),
        income=income,
    )


def checks(declared: int, statements: list[StatementAnalysis], info: dict[Any, InfoFetchResult]) -> list[Any]:
    return [(c.key, c.label, c.value, c.short) for c in service.income_checks(declared, statements, info)]


def test_income_checks_no_sources() -> None:
    assert checks(2_800_000, [], {}) == [
        ("statement", "Хуулгын цалин", None, False),
        ("khur", "ХУР (НДШ)", None, False),
    ]


def test_income_checks_tolerance_boundary() -> None:
    # 10% tolerance: 2_520_000 is exactly 90% of 2_800_000 → not short; one tugrik less is.
    assert checks(2_800_000, [statement(2_520_000)], {"khur": khur(2_519_999)}) == [
        ("statement", "Хуулгын цалин", 2_520_000, False),
        ("khur", "ХУР (НДШ)", 2_519_999, True),
    ]


def test_income_checks_uses_latest_statement_and_ignores_zms() -> None:
    zms = replace(khur(1), source="zms")
    assert checks(2_000_000, [statement(1_000_000), statement(5_000_000)], {"zms": zms}) == [
        ("statement", "Хуулгын цалин", 1_000_000, True),
        ("khur", "ХУР (НДШ)", None, False),
    ]


def test_income_checks_statement_without_salary_and_khur_without_income() -> None:
    assert checks(2_000_000, [statement(None)], {"khur": khur(None)}) == [
        ("statement", "Хуулгын цалин", None, False),
        ("khur", "ХУР (НДШ)", None, False),
    ]


def test_income_checks_above_declared_is_not_short() -> None:
    assert checks(1_000_000, [statement(3_000_000)], {"khur": khur(0)}) == [
        ("statement", "Хуулгын цалин", 3_000_000, False),
        ("khur", "ХУР (НДШ)", 0, True),
    ]


def test_credit_profile_mapping() -> None:
    application, applicant = build(FIXTURES[8])
    p = credit_profile(application, applicant)
    assert (p.id, p.overdue_loans, p.active_loans, p.monthly_income) == (1012, 2, 2, 1_400_000)
