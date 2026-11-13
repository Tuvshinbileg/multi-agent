"""Policy Guard rules, privacy checks and deterministic texts of the specialist agents: pure, no I/O."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from src.domain.modules.agents import explain, privacy
from src.domain.modules.agents.entity import PolicyCheck
from src.domain.modules.agents.policy_rules import (
    PolicyFacts,
    PolicyFinding,
    approve_findings,
    check_policy,
    decision_findings,
    floor_recommendation,
    reject_findings,
    text_findings,
    to_check,
)
from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application
from src.domain.modules.case.entity import Alert, AlertResolution
from src.domain.modules.scoring.entity import IncomeCheck, ScoreResult
from src.domain.modules.scoring.scoring_service import ScoringService


def app(**kw: Any) -> Application:
    base: dict[str, Any] = {
        "id": 1,
        "applicant_id": 1,
        "loan_type": "consumer",
        "amount": 8_000_000,
        "term_months": 24,
        "submitted_at": date(2026, 10, 23),
        "employment_type": "salaried",
        "monthly_income": 2_800_000,
    }
    return Application(**{**base, **kw})


def person(**kw: Any) -> Applicant:
    base: dict[str, Any] = {
        "id": 1,
        "last_name": "А",
        "first_name": "Б",
        "register_masked": "УБ****78",
        "phone": "99112233",
        "employment_type": "salaried",
        "monthly_income": 2_800_000,
        "customer_since": date(2020, 1, 1),
    }
    return Applicant(**{**base, **kw})


def score(**kw: Any) -> ScoreResult:
    base: dict[str, Any] = {"score": 820, "risk_level": "low", "dti": 13.3, "factors": [], "recommendation": "approve"}
    return ScoreResult(**{**base, **kw})


def checks(statement: int | None = 2_800_000, khur: int | None = 2_800_000, short: bool = False) -> list[IncomeCheck]:
    return [
        IncomeCheck(key="statement", label="Хуулгын цалин", value=statement, short=short),
        IncomeCheck(key="khur", label="ХУР (НДШ)", value=khur, short=False),
    ]


def facts(**kw: Any) -> PolicyFacts:
    base: dict[str, Any] = {
        "application": app(),
        "applicant": person(),
        "score": score(),
        "income_checks": checks(),
    }
    return PolicyFacts(**{**base, **kw})


def reasons(findings: list[PolicyFinding]) -> list[tuple[str, str]]:
    return [(f.severity, f.reason) for f in findings]


# --- approve -----------------------------------------------------------------------------------


def test_clean_approve_has_no_findings() -> None:
    assert approve_findings(facts()) == []
    assert check_policy(facts(), "approve") == PolicyCheck(status="pass", reasons=[])


def test_high_risk_score_fails() -> None:
    f = facts(score=score(score=420, risk_level="high", recommendation="reject"))
    assert ("fail", "Скор өндөр эрсдэлтэй (420) — батлах боломжгүй.") in reasons(approve_findings(f))


def test_medium_risk_score_warns() -> None:
    f = facts(score=score(score=600, risk_level="medium", recommendation="request_info"))
    assert reasons(approve_findings(f)) == [("warn", "Скор дунд эрсдэлтэй (600).")]


@pytest.mark.parametrize(("dti", "fails"), [(39.9, False), (40, True), (65.5, True)])
def test_dti_limit(dti: float, fails: bool) -> None:
    found = reasons(approve_findings(facts(score=score(dti=dti))))
    expected = ("fail", f"DTI {dti:g}% нь 40%-ийн босгоос давсан.")
    assert (expected in found) is fails


def test_overdue_term_and_amount_fail() -> None:
    f = facts(
        applicant=person(overdue_loans=2),
        application=app(term_months=48, amount=2_000_000_000),
    )
    found = reasons(approve_findings(f))
    assert ("fail", "2 зээл хугацаа хэтэрсэн байна.") in found
    assert ("fail", "Хугацаа 48 сар нь бүтээгдэхүүний дээд хязгаар 36 сараас хэтэрсэн.") in found
    assert ("fail", "Зээлийн дүн бүтээгдэхүүний хязгаараас гадуур байна.") in found


def test_income_short_and_unverified_warn() -> None:
    assert reasons(approve_findings(facts(income_checks=checks(short=True)))) == [
        ("warn", "Хуулгын цалин: орлого мэдүүлснээс 10%-иас илүү бага.")
    ]
    assert reasons(approve_findings(facts(income_checks=checks(None, None)))) == [
        ("warn", "Орлого баталгаажаагүй (дансны хуулга, ХУР-ын НДШ-ийн мэдээлэл алга).")
    ]


def test_only_unresolved_danger_alerts_count() -> None:
    danger = Alert(id="a", severity="danger", title="x", source="rule")
    warning = Alert(id="b", severity="warning", title="y", source="rule")
    resolved = Alert(
        id="c",
        severity="danger",
        title="z",
        source="rule",
        resolution=AlertResolution(action="dismissed", reason="ok", at=datetime(2026, 1, 1, tzinfo=UTC)),
    )
    found = reasons(approve_findings(facts(alerts=[danger, warning, resolved])))
    assert found == [("warn", "1 ноцтой анхааруулга шийдвэрлэгдээгүй байна.")]


# --- reject / decision ---------------------------------------------------------------------------


def test_rejecting_a_clean_low_risk_case_needs_a_reason() -> None:
    assert reasons(reject_findings(facts()))[0][0] == "warn"
    danger = Alert(id="a", severity="danger", title="x", source="rule")
    assert reject_findings(facts(alerts=[danger])) == []
    assert reject_findings(facts(score=score(risk_level="medium"))) == []


def test_request_info_is_always_allowed() -> None:
    f = facts(applicant=person(overdue_loans=3), score=score(risk_level="high", dti=80))
    assert decision_findings(f, "request_info") == []


def test_decision_against_recommendation_and_unassessed_warn() -> None:
    f = facts(assessed=False, recommendation="reject", score=score(risk_level="high", score=400))
    found = reasons(decision_findings(f, "request_info"))
    assert found == [
        ("warn", "Кейс AI-аар үнэлэгдээгүй байна."),
        ("warn", "Шийдвэр AI-ийн саналаас («Татгалзах») өөр байна."),
    ]


# --- generated text ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Харилцагчийн нас 60 тул",
        "Насны хязгаартай уялдуулна",
        "Хүйс: эмэгтэй",
        "эрэгтэй харилцагч",
        "Төрсөн огноо 1990-12-09",
        "applicant age is high",
        "gender based",
    ],
)
def test_protected_mentions_fail(text: str) -> None:
    assert reasons(text_findings([text])) == [
        ("fail", "Хариултад хамгаалагдсан шинж (нас, хүйс, төрсөн огноо) дурдагдсан байна.")
    ]


@pytest.mark.parametrize("text", ["Насанд хүрсэн биш", "Насан туршийн", "Эрсдэл бага.", "Насос", "page usage"])
def test_ordinary_words_pass(text: str) -> None:
    assert privacy.protected_mentions(text) == []


def test_register_in_text_fails_and_is_masked() -> None:
    assert reasons(text_findings(["Регистр УБ12345678"])) == [
        ("fail", "Хариултад регистрийн бүтэн дугаар орсон байна.")
    ]
    assert privacy.scrub_text("рег: уб12345678.") == "рег: УБ****78."
    assert not privacy.has_register("УБ****78")
    assert not privacy.has_register("УБ123456789")  # 9 digits is not a register


def test_to_check_status_and_dedup() -> None:
    w = PolicyFinding(severity="warn", reason="w")
    f = PolicyFinding(severity="fail", reason="f")
    assert to_check([]) == PolicyCheck(status="pass", reasons=[])
    assert to_check([w, w]) == PolicyCheck(status="warn", reasons=["w"])
    assert to_check([w, f]) == PolicyCheck(status="fail", reasons=["w", "f"])


@pytest.mark.parametrize(
    ("proposed", "floor", "final"),
    [
        ("approve", "approve", "approve"),
        ("request_info", "approve", "request_info"),
        ("reject", "approve", "reject"),
        ("approve", "request_info", "request_info"),
        ("approve", "reject", "reject"),
        ("request_info", "reject", "reject"),
    ],
)
def test_floor_recommendation(proposed: Any, floor: Any, final: str) -> None:
    assert floor_recommendation(proposed, floor) == final


# --- numbers -------------------------------------------------------------------------------------


def test_numbers_must_come_from_the_facts() -> None:
    allowed = privacy.numbers_in('{"amount": 3280000, "dti": 13.3, "period": "2026-05-01"}')
    assert allowed == {3_280_000, 13.3, 2026, 5, 1}
    assert privacy.unsupported_numbers("Орлого 3,280,000₮, DTI 13.3%, 2026-05", allowed) == []
    assert privacy.unsupported_numbers("3 зээл, 10 сар", allowed) == []  # small counts
    assert privacy.unsupported_numbers("DTI 13.4%, 3.28 сая", allowed) == [3.28, 13.4]
    problems = privacy.text_problems("summary", "Скор 999", allowed)
    assert problems == ["summary: өгөгдөлд байхгүй тоо (999) — тоог зөвхөн өгөгдлөөс яг хуулж бич."]


# --- deterministic texts -------------------------------------------------------------------------


def test_score_summary_and_alert_match_the_mock() -> None:
    sc = ScoringService().score(app(id=1040, amount=32_000_000, term_months=48), person(overdue_loans=1))
    assert explain.score_summary(sc).startswith(f"Скор {sc.score}, DTI {sc.dti}% — ")
    alerts = explain.score_alert(1040, sc)
    assert len(alerts) == 1 and alerts[0].id == "agent-score-1040" and alerts[0].source == "agent"
    assert explain.score_alert(1, replace(sc, risk_level="low")) == []
    assert explain.score_summary(score(dti=40.0)) == "Скор 820, DTI 40% — эрсдэл бага тул батлахыг санал болгож байна."


def test_agent_alert_id_is_stable() -> None:
    a = explain.agent_alert_id("credit", 7, "Мөрийтэй тоглоом")
    assert a == explain.agent_alert_id("credit", 7, " мөрийтэй тоглоом ")
    assert a != explain.agent_alert_id("credit", 8, "Мөрийтэй тоглоом")
    assert a.startswith("agent-credit-7-")


def test_policy_alert() -> None:
    assert explain.policy_alert(1, PolicyCheck(status="pass")) == []
    (alert,) = explain.policy_alert(1, PolicyCheck(status="fail", reasons=["x"]))
    assert (alert.id, alert.severity, alert.evidence) == ("agent-policy-1", "danger", ["x"])


def test_fallback_questions() -> None:
    qs = explain.fallback_questions(2_800_000, checks(statement=None, khur=None), [], has_statement=True)
    assert qs == ["Орлогын тодорхойлолт (ажил олгогчоос) ирүүлнэ үү."]
    assert "- " + qs[0] in explain.fallback_message(qs)
