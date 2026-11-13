from datetime import UTC, datetime

from src.domain.modules.case.entity import Alert, Assessment
from src.domain.modules.scoring.scoring_service import ScoringService
from src.infra.agent.policy_guard import PolicyGuard
from tests.infra.agent.specialists.conftest import APP_ID, Case


def assessment(case: Case, **kw: object) -> Assessment:
    sc = ScoringService().score(case.application, case.applicant)
    base: dict[str, object] = {
        "application_id": APP_ID,
        "recommendation": sc.recommendation,
        "score": sc.score,
        "risk_level": sc.risk_level,
        "dti": sc.dti,
        "factors": sc.factors,
        "summary": "Эрсдэл бага.",
        "generated_at": datetime(2026, 11, 5, tzinfo=UTC),
    }
    return Assessment(**{**base, **kw})  # type: ignore[arg-type]


async def test_clean_case_passes(case: Case) -> None:
    case.assessment = assessment(case)
    check = await PolicyGuard(**case.kwargs()).check(APP_ID, "approve")
    assert check.status == "pass" and check.reasons == []


async def test_unassessed_case_warns(case: Case) -> None:
    check = await PolicyGuard(**case.kwargs()).check(APP_ID, "approve")
    assert check.status == "warn"
    assert check.reasons == ["Кейс AI-аар үнэлэгдээгүй байна."]


async def test_approving_against_policy_fails(case: Case) -> None:
    case.applicant.overdue_loans = 1
    case.application.amount = 40_000_000
    case.assessment = assessment(case)
    check = await PolicyGuard(**case.kwargs()).check(APP_ID, "approve")
    assert check.status == "fail"
    assert "1 зээл хугацаа хэтэрсэн байна." in check.reasons
    assert any(r.startswith("Шийдвэр AI-ийн саналаас") for r in check.reasons)


async def test_no_decision_checks_the_ai_recommendation(case: Case) -> None:
    case.assessment = assessment(case, recommendation="approve")
    case.alerts = [Alert(id="rule-dti-1", severity="danger", title="DTI өндөр", source="rule")]
    check = await PolicyGuard(**case.kwargs()).check(APP_ID)
    assert check.status == "warn"
    assert check.reasons == ["1 ноцтой анхааруулга шийдвэрлэгдээгүй байна."]


async def test_protected_attribute_in_ai_text_fails(case: Case) -> None:
    case.assessment = assessment(case, summary="Харилцагчийн насны улмаас эрсдэл бага.")
    check = await PolicyGuard(**case.kwargs()).check(APP_ID, "approve")
    assert check.status == "fail"
    assert check.reasons == ["Хариултад хамгаалагдсан шинж (нас, хүйс, төрсөн огноо) дурдагдсан байна."]
