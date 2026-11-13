"""ApplicationService, CaseService, PortfolioService over the real unit of work (SQLite) and the seeded demo.

IScoringService is a MagicMock(spec=...) where the test is about the service, not the rules.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from scripts.seed import seed
from src.domain.modules.application.entity import ApplicationFilter
from src.domain.modules.application.service import ApplicationInput
from src.domain.modules.case.entity import Alert, Assessment
from src.domain.modules.external_info.entity import InfoFetchResult, InfoSubject
from src.domain.modules.scoring.entity import ScoreFactor
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.entity import StatementAnalysis
from src.domain.shared.exceptions import ConflictError, NotFoundError, ValidationError
from src.infra.database.alchemist.session import Database
from src.infra.services.application_service import ApplicationService, validate_input
from src.infra.services.case_service import CaseService
from src.infra.services.portfolio_service import PortfolioService
from tests.infra.repositories.a1_support import make_cipher, make_uow, open_database

FIXTURES = Path(__file__).parents[2] / "contract" / "fixtures"
TODAY = date(2026, 11, 6)
NOW = datetime(2026, 11, 6, 3, 0, tzinfo=UTC)


def fixture(name: str) -> dict[str, Any]:
    fx: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return fx


@pytest.fixture
async def db(migrated_url: str) -> AsyncIterator[Database]:
    async with open_database(migrated_url) as d:
        await seed(d, make_cipher())
        yield d


@pytest.fixture
def scoring() -> MagicMock:
    m = MagicMock(spec=IScoringService)
    m.rule_alerts.return_value = [Alert(id="rule-tenure-x", severity="info", title="Шинэ харилцагч", source="rule")]
    return m


@pytest.fixture
def apps(db: Database, scoring: MagicMock) -> ApplicationService:
    return ApplicationService(make_uow(db), make_cipher(), scoring, today=lambda: TODAY, now=lambda: NOW)


@pytest.fixture
def cases(db: Database) -> CaseService:
    return CaseService(make_uow(db), today=lambda: TODAY, now=lambda: NOW)


def form(**kw: Any) -> ApplicationInput:
    return ApplicationInput(**{**fixture("applications_create_201")["request"], **kw})


# --- applications -------------------------------------------------------------------------------------------------


def test_validation_messages_match_the_mock_fixture() -> None:
    fx = fixture("applications_create_422")
    raw = {k: (None if v == "" and k in ("employment_type", "loan_type") else v) for k, v in fx["request"].items()}
    assert validate_input(ApplicationInput(**raw)) == fx["body"]["errors"]


def test_term_limit_follows_the_loan_type() -> None:
    assert validate_input(form(loan_type="salary", term_months=36)) == {"term_months": "Хугацаа 3–24 сар байна."}
    assert validate_input(form(loan_type=None, term_months=400))["term_months"] == "Хугацаа 3–360 сар байна."
    assert "term_months" not in validate_input(form(loan_type=None, term_months=240))


async def test_submit_new_applicant(apps: ApplicationService, cases: CaseService, scoring: MagicMock) -> None:
    created = await apps.submit(form())
    assert created.id == 1048 and created.status == "new" and created.submitted_at == TODAY
    detail = await apps.get(created.id)
    assert detail.applicant.register_masked == "УБ****12" and detail.applicant.customer_since == TODAY
    progress = await cases.progress(created.id)
    assert (progress.current_step, progress.state) == ("data_fetch", "active")
    assert [(e.step, e.date) for e in progress.events] == [("received", "2026-11-06")]
    assert [a.id for a in await cases.alerts(created.id)] == ["rule-tenure-x"]
    scoring.rule_alerts.assert_called_once()


async def test_submit_returning_applicant_reuses_the_record(apps: ApplicationService) -> None:
    # УБ95031412 is Ганбаатар Бат-Эрдэнэ in the demo (applications 1023, 958).
    created = await apps.submit(form(register_no="УБ95031412", last_name="Ганбаатар", first_name="Бат-Эрдэнэ"))
    assert created.id is not None
    detail = await apps.get(created.id)
    rows = await apps.search(ApplicationFilter(query="Бат-Эрдэнэ"))
    assert {r.id for r in rows} == {created.id, 1023, 958}
    assert detail.applicant.phone == "99112233" and detail.applicant.monthly_income == 2_500_000


async def test_submit_invalid_raises_field_errors(apps: ApplicationService) -> None:
    with pytest.raises(ValidationError) as e:
        await apps.submit(form(amount=100))
    assert e.value.errors == {"amount": "Дүн 500,000₮ – 1,000,000,000₮ хооронд байна."}


async def test_get_unknown_is_not_found(apps: ApplicationService) -> None:
    with pytest.raises(NotFoundError):
        await apps.get(1)


async def test_portfolio_service(db: Database) -> None:
    stats = await PortfolioService(make_uow(db)).stats(6)
    assert stats.months == ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]


# --- cases ------------------------------------------------------------------------------------------------------


async def test_resolve_saved_alert(cases: CaseService) -> None:
    alert = Alert(id="rule-overdue-1040", severity="warning", title="x", source="rule")
    resolved = await cases.resolve_alert(1040, alert, "acknowledged", "  Зээлдэгч тайлбар өгсөн ")
    assert resolved.severity == "danger"  # the stored alert, not the request's copy
    got = next(a for a in await cases.alerts(1040) if a.id == "rule-overdue-1040")
    assert got.resolution is not None and got.resolution.reason == "Зээлдэгч тайлбар өгсөн" and got.resolution.at == NOW


async def test_resolve_unsaved_agent_alert_stores_it(cases: CaseService) -> None:
    alert = Alert(id="agent-1", severity="warning", title="Орлого зөрүүтэй", source="agent")
    await cases.resolve_alert(1040, alert, "dismissed", "Шалгасан")
    got = (await cases.alerts(1040))[-1]
    assert got.id == "agent-1" and got.resolution is not None and got.resolution.action == "dismissed"


async def test_resolve_needs_reason_and_case(cases: CaseService) -> None:
    alert = Alert(id="a", severity="info", title="t", source="agent")
    with pytest.raises(ValidationError) as e:
        await cases.resolve_alert(1040, alert, "dismissed", "  ")
    assert e.value.errors == {"reason": "Шалтгаан заавал оруулна."}
    with pytest.raises(NotFoundError):
        await cases.resolve_alert(1, alert, "dismissed", "x")


async def test_raise_alerts_dedupes(cases: CaseService) -> None:
    a = Alert(id="agent-2", severity="warning", title="t", source="agent")
    assert await cases.raise_alerts(1036, [a, a]) == [a]
    assert await cases.raise_alerts(1036, [a]) == []


async def test_assessment_not_found_and_found(cases: CaseService) -> None:
    with pytest.raises(NotFoundError, match="not found"):
        await cases.assessment(1036)
    assert (await cases.assessment(1018)).score == 820


async def test_save_assessment_stamps_basis(cases: CaseService, db: Database) -> None:
    uow = make_uow(db)
    async with uow:
        await uow.info_pulls.save(
            1040,
            InfoFetchResult(
                source="zms",
                fetched_at="2026-11-05 14:58",
                subject=InfoSubject(full_name="Батсүх Номин", register_masked="СХ****63"),
            ),
        )
        await uow.statements.save(
            StatementAnalysis(
                id="st-1",
                bank="khan",
                file_name="a.pdf",
                period_from="2026-05-01",
                period_to="2026-10-31",
                avg_inflow=0,
                avg_outflow=0,
                avg_balance=0,
                salary=None,
                loan_payments=0,
                transaction_count=0,
                application_id=1040,
            )
        )
        await uow.commit()
    saved = await cases.save_assessment(
        Assessment(
            application_id=1040,
            recommendation="request_info",
            score=600,
            risk_level="medium",
            dti=40.0,
            factors=[ScoreFactor(label="x", impact="negative")],
            summary="s",
            generated_at=NOW,
            statement_ids=["forged"],
        )
    )
    assert saved.statement_ids == ["st-1"]
    assert saved.alert_ids == [a.id for a in await cases.alerts(1040)]
    assert saved.info_fetched == {"zms": "2026-11-05 14:58"}
    assert asdict(await cases.assessment(1040)) == asdict(saved)


async def test_case_applicant_history_and_info(cases: CaseService) -> None:
    c = await cases.applicant(1023)
    assert [h.id for h in c.history] == [958] and c.info == {}
    assert (await cases.applicant(1040)).history == []
    with pytest.raises(NotFoundError):
        await cases.applicant(5)


async def test_record_decision_approve(cases: CaseService, apps: ApplicationService) -> None:
    await cases.save_assessment(
        Assessment(
            application_id=1031,
            recommendation="approve",
            score=800,
            risk_level="low",
            dti=10.0,
            factors=[],
            summary="s",
            generated_at=NOW,
        )
    )
    out = await cases.record_decision(1031, "approve", " ok ")
    assert out.assessment is not None and out.assessment.decision is not None
    assert out.assessment.decision.comment == "ok"
    assert (out.progress.current_step, out.progress.state) == ("contract", "active")
    assert (await apps.get(1031)).application.status == "approved"
    stored = await cases.assessment(1031)
    assert stored.decision is not None and stored.decision.decision == "approve" and stored.decision.at == NOW
    with pytest.raises(ConflictError):
        await cases.record_decision(1031, "reject")


async def test_record_decision_without_assessment_and_after_request_info(
    cases: CaseService, apps: ApplicationService
) -> None:
    out = await cases.record_decision(1036, "request_info")
    assert out.assessment is None
    assert (out.progress.current_step, out.progress.state) == ("analysis", "waiting")
    assert out.progress.events[-1].note == "Нэмэлт мэдээлэл хүссэн"
    assert (await apps.get(1036)).application.status == "info_requested"
    out = await cases.record_decision(1036, "reject", "DTI өндөр")
    assert (out.progress.current_step, out.progress.state, out.progress.events[-1].note) == (
        "decision",
        "rejected",
        "DTI өндөр",
    )


async def test_request_info_then_final_decision_on_an_assessment(cases: CaseService) -> None:
    await cases.save_assessment(
        Assessment(
            application_id=1044,
            recommendation="request_info",
            score=600,
            risk_level="medium",
            dti=30.0,
            factors=[],
            summary="s",
            generated_at=NOW,
        )
    )
    await cases.record_decision(1044, "request_info")
    out = await cases.record_decision(1044, "approve")
    assert out.assessment is not None and out.assessment.decision is not None
    assert out.assessment.decision.decision == "approve"


async def test_unknown_case(cases: CaseService) -> None:
    with pytest.raises(NotFoundError):
        await cases.progress(1)
    with pytest.raises(NotFoundError):
        await cases.alerts(1)
    with pytest.raises(NotFoundError):
        await cases.record_decision(1, "approve")
