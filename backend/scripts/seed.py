"""Demo data: the frontend mock fixtures (frontend/src/lib/mock/data.ts + progress/alerts/assessments.ts).

    uv run alembic upgrade head
    uv run python scripts/seed.py

Idempotent: records that already exist (application id, applicant register, case alert id, ...) are left alone.
Registers go in through IRegisterCipher (encrypted + HMAC), exactly as a submitted form would.
Progress and decision dates follow the mock (progress.ts, assessments.ts); scores and rule alerts come from
IScoringService, which implements the mock's rules, so the demo looks the same.
"""

import asyncio
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path

from sqlalchemy import text, update

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.domain.modules.applicant.entity import Applicant  # noqa: E402
from src.domain.modules.application.entity import Application  # noqa: E402
from src.domain.modules.case.entity import (  # noqa: E402
    Assessment,
    CaseProgress,
    DecisionRecord,
    ProgressEvent,
)
from src.domain.modules.scoring.entity import ScoreResult  # noqa: E402
from src.domain.modules.scoring.scoring_service import ScoringService  # noqa: E402
from src.domain.modules.scoring.service import IScoringService  # noqa: E402
from src.domain.shared.codes import (  # noqa: E402
    LOAN_STEP_CODES,
    Decision,
    EmploymentType,
    LoanStep,
    LoanType,
    Status,
    StepState,
)
from src.domain.shared.register import IRegisterCipher, RegisterNo  # noqa: E402
from src.infra.database.alchemist.models import ApplicationModel, PortfolioMonthModel  # noqa: E402
from src.infra.database.alchemist.session import Database  # noqa: E402
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork  # noqa: E402

ULAANBAATAR = timezone(timedelta(hours=8))


@dataclass(frozen=True, kw_only=True)
class Fixture:
    id: int
    applicant: str  # "Last First"
    register_no: str
    phone: str  # synthetic; the mock only has the masked form (first 4 digits)
    employment_type: EmploymentType
    monthly_income: int
    customer_since: str
    active_loans: int
    overdue_loans: int
    loan_type: LoanType
    amount: int
    term_months: int
    status: Status
    submitted_at: str


# frontend/src/lib/mock/data.ts APPLICATIONS (synthetic people)
APPLICATIONS: list[Fixture] = [
    Fixture(
        id=1023,
        applicant="Ганбаатар Бат-Эрдэнэ",
        register_no="УБ95031412",
        phone="99110000",
        employment_type="salaried",
        monthly_income=2_800_000,
        customer_since="2021-04-12",
        active_loans=1,
        overdue_loans=0,
        loan_type="consumer",
        amount=8_000_000,
        term_months=24,
        status="new",
        submitted_at="2026-10-21",
    ),  # noqa: E501
    Fixture(
        id=1031,
        applicant="Должинсүрэн Сарантуяа",
        register_no="ЧД88072147",
        phone="88050000",
        employment_type="business_owner",
        monthly_income=6_500_000,
        customer_since="2019-08-03",
        active_loans=2,
        overdue_loans=0,
        loan_type="business",
        amount=45_000_000,
        term_months=36,
        status="in_review",
        submitted_at="2026-10-20",
    ),  # noqa: E501
    Fixture(
        id=1036,
        applicant="Энхтайван Тэмүүлэн",
        register_no="БЗ01110508",
        phone="95040000",
        employment_type="salaried",
        monthly_income=1_900_000,
        customer_since="2023-01-17",
        active_loans=0,
        overdue_loans=0,
        loan_type="salary",
        amount=3_500_000,
        term_months=12,
        status="new",
        submitted_at="2026-10-22",
    ),  # noqa: E501
    Fixture(
        id=1040,
        applicant="Батсүх Номин",
        register_no="СХ93042863",
        phone="99180000",
        employment_type="self_employed",
        monthly_income=2_200_000,
        customer_since="2022-06-29",
        active_loans=1,
        overdue_loans=1,
        loan_type="auto",
        amount=32_000_000,
        term_months=48,
        status="in_review",
        submitted_at="2026-10-22",
    ),  # noqa: E501
    Fixture(
        id=1044,
        applicant="Мөнхбат Хулан",
        register_no="УЕ90120991",
        phone="86110000",
        employment_type="salaried",
        monthly_income=4_100_000,
        customer_since="2020-11-05",
        active_loans=0,
        overdue_loans=0,
        loan_type="mortgage",
        amount=180_000_000,
        term_months=240,
        status="new",
        submitted_at="2026-10-23",
    ),  # noqa: E501
    Fixture(
        id=1047,
        applicant="Цэрэндорж Ариунболд",
        register_no="ДГ61021825",
        phone="99070000",
        employment_type="pensioner",
        monthly_income=950_000,
        customer_since="2015-02-14",
        active_loans=1,
        overdue_loans=0,
        loan_type="consumer",
        amount=2_000_000,
        term_months=18,
        status="new",
        submitted_at="2026-10-23",
    ),  # noqa: E501
    Fixture(
        id=1018,
        applicant="Оюунчимэг Гэрэлмаа",
        register_no="ХО87093074",
        phone="94330000",
        employment_type="salaried",
        monthly_income=3_300_000,
        customer_since="2018-09-21",
        active_loans=1,
        overdue_loans=0,
        loan_type="consumer",
        amount=6_000_000,
        term_months=24,
        status="approved",
        submitted_at="2026-10-15",
    ),  # noqa: E501
    Fixture(
        id=958,
        applicant="Ганбаатар Бат-Эрдэнэ",
        register_no="УБ95031412",
        phone="99110000",
        employment_type="salaried",
        monthly_income=2_400_000,
        customer_since="2021-04-12",
        active_loans=1,
        overdue_loans=0,
        loan_type="salary",
        amount=4_000_000,
        term_months=12,
        status="approved",
        submitted_at="2025-11-03",
    ),  # noqa: E501
    Fixture(
        id=1012,
        applicant="Пүрэвдорж Билгүүн",
        register_no="ӨМ99062330",
        phone="88900000",
        employment_type="self_employed",
        monthly_income=1_400_000,
        customer_since="2024-03-02",
        active_loans=2,
        overdue_loans=2,
        loan_type="auto",
        amount=28_000_000,
        term_months=60,
        status="rejected",
        submitted_at="2026-10-10",
    ),  # noqa: E501
]


def _position(a: Fixture) -> tuple[LoanStep, StepState, str | None]:
    """progress.ts positionFor."""
    match a.status:
        case "new":
            return "data_fetch", "active", None
        case "in_review":
            if a.overdue_loans > 0:
                return "analysis", "waiting", "ЗМС-д хугацаа хэтэрсэн зээл илэрсэн — тайлбар хүлээж буй"
            return "analysis", "active", None
        case "info_requested":
            return "analysis", "waiting", "Нэмэлт баримт хүлээж буй"
        case "approved":
            return ("contract", "active", None) if a.submitted_at >= "2026-10-01" else ("disbursement", "done", None)
        case _:
            return "decision", "rejected", "Өр/орлогын харьцаа болон хугацаа хэтрэлтээр татгалзсан"


def build_progress(a: Fixture) -> CaseProgress:
    """progress.ts buildProgress: a date on each finished step (two days apart), the note on the current one."""
    step, state, note = _position(a)
    current = LOAN_STEP_CODES.index(step)
    last = current if state == "done" else current - 1
    submitted = date.fromisoformat(a.submitted_at)
    events = [
        ProgressEvent(step=s, date=(submitted + timedelta(days=i * 2)).isoformat())
        for i, s in enumerate(LOAN_STEP_CODES[: last + 1])
    ]
    if note:
        events.append(ProgressEvent(step=step, note=note))
    return CaseProgress(application_id=a.id, current_step=step, state=state, events=events)


def _at(day: str, days: int, hh_mm: str) -> datetime:
    """assessments.ts at(): a local (UTC+8) time `days` after `day`, as UTC."""
    local = datetime.combine(date.fromisoformat(day) + timedelta(days=days), time.fromisoformat(hh_mm), ULAANBAATAR)
    return local.astimezone(UTC)


def build_assessment(a: Fixture, sc: ScoreResult) -> tuple[Assessment, DecisionRecord] | None:
    """assessments.ts seed(): decided fixtures come with the evaluation and decision they were made with."""
    if a.status not in ("approved", "rejected"):
        return None
    head = f"Скор {sc.score}, DTI {sc.dti:g}%"
    summary = {
        "approve": f"{head} — эрсдэл бага тул батлахыг санал болгож байна.",
        "reject": f"{head} — эрсдэл өндөр тул татгалзахыг санал болгож байна.",
        "request_info": f"{head} — нэмэлт баримт (орлогын тодорхойлолт) авахыг санал болгож байна.",
    }[sc.recommendation]
    assessment = Assessment(
        application_id=a.id,
        recommendation=sc.recommendation,
        score=sc.score,
        risk_level=sc.risk_level,
        dti=sc.dti,
        factors=sc.factors,
        summary=summary,
        generated_at=_at(a.submitted_at, 1, "10:15"),
    )
    decision: Decision = "approve" if a.status == "approved" else "reject"
    return assessment, DecisionRecord(decision=decision, at=_at(a.submitted_at, 2, "11:40"))


# --- seeding ----------------------------------------------------------------------------------------------------


# frontend/src/lib/mock/data.ts PORTFOLIO: (month, disbursed ₮mln, loans, NPL %)
PORTFOLIO: list[tuple[str, float, int, float]] = [
    ("2026-05", 1240, 86, 3.1),
    ("2026-06", 1385, 94, 3.0),
    ("2026-07", 1510, 103, 2.8),
    ("2026-08", 1420, 97, 2.9),
    ("2026-09", 1655, 112, 2.7),
    ("2026-10", 1180, 79, 2.6),
]


@dataclass
class SeedReport:
    applicants: int = 0
    applications: int = 0
    alerts: int = 0
    assessments: int = 0
    portfolio_months: int = 0


async def seed(database: Database, cipher: IRegisterCipher, scoring: IScoringService | None = None) -> SeedReport:
    """Rule alerts and scores come from the real scoring rules (same numbers as the mock's)."""
    scoring = scoring or ScoringService()
    report = SeedReport()
    uow = SqlAlchemyUnitOfWork(database.session_factory)
    async with uow:
        # Newest first, so an applicant with several applications gets the latest profile.
        for a in sorted(APPLICATIONS, key=lambda x: x.submitted_at, reverse=True):
            register = RegisterNo.parse(a.register_no)
            reg_hash = cipher.lookup_hash(register)
            applicant = await uow.applicants.get_by_register_hash(reg_hash)
            if applicant is None:
                last, first = a.applicant.split(" ", 1)
                applicant = await uow.applicants.create(
                    Applicant(
                        id=None,
                        last_name=last,
                        first_name=first,
                        register_masked=register.masked,
                        phone=a.phone,
                        employment_type=a.employment_type,
                        monthly_income=a.monthly_income,
                        customer_since=date.fromisoformat(a.customer_since),
                        active_loans=a.active_loans,
                        overdue_loans=a.overdue_loans,
                    ),
                    register_token=cipher.encrypt(register),
                    register_hash=reg_hash,
                )
                report.applicants += 1
            assert applicant.id is not None

            application = await uow.applications.get(a.id)
            if application is None:
                application = await uow.applications.create(
                    Application(
                        id=a.id,
                        applicant_id=applicant.id,
                        loan_type=a.loan_type,
                        amount=a.amount,
                        term_months=a.term_months,
                        status=a.status,
                        submitted_at=date.fromisoformat(a.submitted_at),
                        employment_type=a.employment_type,
                        monthly_income=a.monthly_income,
                    )
                )
                report.applications += 1
                progress = build_progress(a)
                if progress.state == "done" and progress.events:  # paid out: counts in the portfolio
                    paid = date.fromisoformat(progress.events[-1].date or a.submitted_at)
                    await uow.session.execute(
                        update(ApplicationModel).where(ApplicationModel.id == a.id).values(disbursed_at=paid)
                    )

            if await uow.progress.get(a.id) is None:
                await uow.progress.save(build_progress(a))

            alerts = scoring.rule_alerts(application, applicant)
            report.alerts += len(await uow.alerts.add_many(a.id, alerts))

            built = build_assessment(a, scoring.score(application, applicant))
            if built and await uow.assessments.latest(a.id) is None:
                assessment, decision = built
                saved = await uow.assessments.save(assessment)
                saved.record_decision(decision)
                await uow.assessments.update_decision(saved)
                report.assessments += 1

        for month, disbursed, count, npl in PORTFOLIO:
            if await uow.session.get(PortfolioMonthModel, month) is None:
                uow.session.add(
                    PortfolioMonthModel(month=month, disbursed_mln=disbursed, count=count, npl_pct=npl, source="seed")
                )
                report.portfolio_months += 1

        if uow.session.get_bind().dialect.name == "postgresql":
            # Explicit ids don't move the serial: point it past the demo ids.
            await uow.session.execute(
                text("SELECT setval(pg_get_serial_sequence('applications', 'id'), (SELECT MAX(id) FROM applications))")
            )
        await uow.commit()
    return report


async def main() -> None:
    from src.config.dependency import Container

    container = Container()
    database = container.database()
    try:
        report = await seed(database, container.register_cipher())
    finally:
        await database.dispose()
    print(
        f"seeded: {report.applicants} applicants, {report.applications} applications, "
        f"{report.alerts} alerts, {report.assessments} assessments, {report.portfolio_months} portfolio months"
    )


if __name__ == "__main__":
    asyncio.run(main())
