"""SQLAlchemy repositories + unit of work on a migrated SQLite database."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationFilter
from src.domain.modules.case.entity import (
    Alert,
    AlertResolution,
    Assessment,
    AuditEntry,
    CaseProgress,
    DecisionRecord,
    ProgressEvent,
)
from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.scoring.entity import ScoreFactor
from src.domain.modules.statement.entity import (
    DocFocus,
    MonthlyFlow,
    Salary,
    StatementAnalysis,
    StatementFlag,
    Transaction,
)
from src.domain.shared.register import RegisterNo
from src.infra.database.alchemist.models import ApplicantModel, ApplicationModel, AuditLogModel
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.security.register_cipher import FernetRegisterCipher

REG = RegisterNo("СХ93042863")


async def _applicant(
    uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher, reg: RegisterNo = REG, overdue: int = 1
) -> int:
    a = await uow.applicants.create(
        Applicant(
            id=None,
            last_name="Батсүх",
            first_name="Номин",
            register_masked=reg.masked,
            phone="99180000",
            employment_type="self_employed",
            monthly_income=2_200_000,
            customer_since=date(2022, 6, 29),
            active_loans=1,
            overdue_loans=overdue,
        ),
        register_token=cipher.encrypt(reg),
        register_hash=cipher.lookup_hash(reg),
    )
    assert a.id is not None
    return a.id


def _app(applicant_id: int, **kw: object) -> Application:
    base: dict[str, object] = dict(
        id=None,
        applicant_id=applicant_id,
        loan_type="auto",
        amount=32_000_000,
        term_months=48,
        status="in_review",
        submitted_at=date(2026, 10, 22),
        employment_type="self_employed",
        monthly_income=2_200_000,
    )
    base.update(kw)
    return Application(**base)  # type: ignore[arg-type]


async def test_applicant_roundtrip_keeps_register_encrypted(
    uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher
) -> None:
    async with uow:
        aid = await _applicant(uow, cipher)
        await uow.commit()
    async with uow:
        got = await uow.applicants.get(aid)
        assert got is not None and got.full_name == "Батсүх Номин" and got.register_masked == "СХ****63"
        assert (await uow.applicants.get_by_register_hash(cipher.lookup_hash(REG))) == got
        token = await uow.applicants.get_register_token(aid)
        assert token and cipher.decrypt(token) == REG
        row = await uow.session.scalar(select(ApplicantModel).where(ApplicantModel.id == aid))
        assert row is not None and REG.value not in (row.register_token + row.register_hash + row.register_masked)
        got.phone, got.overdue_loans = "99112233", 0
        await uow.applicants.update(got)
        await uow.commit()
    async with uow:
        again = await uow.applicants.get(aid)
        assert again is not None and again.phone == "99112233" and again.overdue_loans == 0
        assert await uow.applicants.get(9999) is None


async def test_uow_rolls_back_without_commit(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    async with uow:
        aid = await _applicant(uow, cipher)
    async with uow:
        assert await uow.applicants.get(aid) is None
    with pytest.raises(RuntimeError):
        _ = uow.session


async def test_application_search_and_history(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    async with uow:
        a1 = await _applicant(uow, cipher)
        a2 = await _applicant(uow, cipher, RegisterNo("УБ95031412"))
        await uow.applications.create(_app(a1, id=1040))
        await uow.applications.create(_app(a1, id=958, status="approved", submitted_at=date(2025, 11, 3)))
        new = await uow.applications.create(
            _app(a2, loan_type="consumer", status="new", submitted_at=date(2026, 10, 23))
        )
        await uow.commit()
    assert new.id == 1041  # autoincrement continues after explicit ids
    async with uow:
        all_rows = await uow.applications.search(ApplicationFilter())
        assert [r.id for r in all_rows] == [1041, 1040, 958]  # newest first
        assert all_rows[1].applicant_name == "Батсүх Номин"
        by_status = await uow.applications.search(ApplicationFilter(status=["new", "in_review"]))
        assert [r.id for r in by_status] == [1041, 1040]
        by_type = await uow.applications.search(ApplicationFilter(loan_type=["consumer"]))
        assert [r.id for r in by_type] == [1041]
        week = await uow.applications.search(
            ApplicationFilter(submitted_from=date(2026, 10, 19), submitted_to=date(2026, 10, 25))
        )
        assert [r.id for r in week] == [1041, 1040]
        assert [r.id for r in await uow.applications.search(ApplicationFilter(query="#958"))] == [958]
        assert [r.id for r in await uow.applications.search(ApplicationFilter(query="Номин"))] == [1041, 1040, 958]
        assert [r.id for r in await uow.applications.search(ApplicationFilter(limit=1, offset=1))] == [1040]
        history = await uow.applications.list_for_applicant(a1, exclude_id=1040)
        assert [h.id for h in history] == [958]
        await uow.applications.set_status(1040, "approved")
        got = await uow.applications.get(1040)
        assert got is not None and got.status == "approved"
        assert await uow.applications.get(1) is None


async def test_portfolio_from_disbursements(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    async with uow:
        good = await _applicant(uow, cipher, RegisterNo("УБ95031412"), overdue=0)
        bad = await _applicant(uow, cipher)  # has an overdue loan
        await uow.applications.create(_app(good, id=1, amount=3_000_000, submitted_at=date(2026, 8, 1)))
        await uow.applications.create(_app(bad, id=2, amount=1_000_000, submitted_at=date(2026, 9, 1)))
        await uow.applications.create(_app(good, id=3, status="new", submitted_at=date(2026, 10, 5)))
        for app_id, paid in ((1, date(2026, 8, 10)), (2, date(2026, 9, 12))):
            row = await uow.session.get(ApplicationModel, app_id)
            assert row is not None
            row.disbursed_at = paid
        await uow.commit()
    async with uow:
        p = await uow.applications.portfolio(3)
    assert p.months == ["2026-08", "2026-09", "2026-10"]
    assert p.disbursed_mln == [3.0, 1.0, 0.0]
    assert p.counts == [1, 1, 0]
    assert p.npl_pct == [0.0, 25.0, 25.0]


async def test_portfolio_empty_db(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        p = await uow.applications.portfolio(6)
    assert len(p.months) == 6 and p.counts == [0] * 6 and p.npl_pct == [0.0] * 6


async def test_progress_save_replaces_events(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    async with uow:
        await uow.applications.create(_app(await _applicant(uow, cipher), id=7))
        first = CaseProgress(
            application_id=7,
            current_step="data_fetch",
            state="active",
            events=[ProgressEvent(step="received", date="2026-10-22")],
        )
        await uow.progress.save(first)
        assert await uow.progress.get(7) == first
        second = first.after_decision("reject", "2026-10-25", "DTI")
        await uow.progress.save(second)
        assert await uow.progress.get(7) == second
        await uow.commit()
    async with uow:
        assert await uow.progress.get(7) == second
        assert await uow.progress.get(8) is None


async def test_alerts_dedupe_order_and_latest_resolution(
    uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher
) -> None:
    at = datetime(2026, 11, 5, 10, tzinfo=UTC)
    a = Alert(id="rule-overdue-7", severity="danger", title="t", source="rule", evidence=["x"], applicant_tab="zms")
    b = Alert(
        id="stmt-1-0",
        severity="warning",
        title="s",
        source="statement",
        focus=DocFocus(label="f", doc="1", ids=["t1"]),
    )
    async with uow:
        await uow.applications.create(_app(await _applicant(uow, cipher), id=7))
        assert [x.id for x in await uow.alerts.add_many(7, [a, b])] == ["rule-overdue-7", "stmt-1-0"]
        assert await uow.alerts.add_many(7, [a]) == []
        a.resolution = AlertResolution(action="acknowledged", reason="first", at=at)
        await uow.alerts.save_resolution(7, a)
        a.resolution = AlertResolution(action="dismissed", reason="second", at=at + timedelta(hours=1))
        await uow.alerts.save_resolution(7, a)
        await uow.commit()
    async with uow:
        got = await uow.alerts.list_for_case(7)
    assert [x.id for x in got] == ["rule-overdue-7", "stmt-1-0"]
    assert got[0].resolution == AlertResolution(action="dismissed", reason="second", at=at + timedelta(hours=1))
    assert got[0].evidence == ["x"] and got[0].applicant_tab == "zms"
    assert got[1].focus == DocFocus(label="f", doc="1", ids=["t1"]) and got[1].resolution is None


async def test_assessment_latest_and_decision(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    t0 = datetime(2026, 10, 16, 2, 15, tzinfo=UTC)
    first = Assessment(
        application_id=7,
        recommendation="approve",
        score=820,
        risk_level="low",
        dti=8.5,
        factors=[ScoreFactor(label="Орлого", impact="positive", detail="ok")],
        summary="s",
        generated_at=t0,
        statement_ids=[],
        alert_ids=["a"],
        info_fetched={"zms": "2026-11-05 14:58"},
    )
    async with uow:
        await uow.applications.create(_app(await _applicant(uow, cipher), id=7))
        assert await uow.assessments.latest(7) is None
        saved = await uow.assessments.save(first)
        saved.record_decision(DecisionRecord(decision="approve", at=t0 + timedelta(days=1), comment="ok"))
        await uow.assessments.update_decision(saved)
        await uow.commit()
    async with uow:
        got = await uow.assessments.latest(7)
        assert got == saved
        # A new evaluation supersedes the decided one.
        await uow.assessments.save(Assessment(**{**_fields(first), "generated_at": t0 + timedelta(days=2)}))
        newer = await uow.assessments.latest(7)
        assert newer is not None and newer.decision is None and newer.generated_at == t0 + timedelta(days=2)
        await uow.commit()


def _fields(a: Assessment) -> dict[str, object]:
    return {k: getattr(a, k) for k in a.__slots__}  # type: ignore[attr-defined]


async def test_info_pulls_latest_per_source(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    def pull(source: str, at: str, income: int | None = None) -> InfoFetchResult:
        return InfoFetchResult(
            source=source,  # type: ignore[arg-type]
            fetched_at=at,
            subject=InfoSubject(full_name="Батсүх Номин", register_masked="СХ****63"),
            summary=[InfoSummaryItem(label="Идэвхтэй зээл", value="1", tone="danger")],
            sections=[InfoSection(title="T", columns=["a"], rows=[["1"]], empty="-")],
            income=income,
        )

    async with uow:
        await uow.applications.create(_app(await _applicant(uow, cipher), id=7))
        await uow.info_pulls.save(7, pull("zms", "2026-11-05 14:00"))
        await uow.info_pulls.save(7, pull("zms", "2026-11-05 14:58"))
        await uow.info_pulls.save(7, pull("khur", "2026-11-05 14:15", income=1_800_000))
        await uow.commit()
    async with uow:
        info = await uow.info_pulls.latest_for_case(7)
    assert info["zms"].fetched_at == "2026-11-05 14:58" and info["zms"].application_id == 7
    assert info["khur"].income == 1_800_000 and info["khur"].sections[0].empty == "-"
    assert info["zms"].summary[0].tone == "danger"


async def test_statements_newest_first_and_resave(uow: SqlAlchemyUnitOfWork, cipher: FernetRegisterCipher) -> None:
    def st(sid: str, n: int) -> StatementAnalysis:
        return StatementAnalysis(
            id=sid,
            bank="khan",
            file_name=f"{sid}.pdf",
            period_from="2026-05-01",
            period_to="2026-10-31",
            avg_inflow=1,
            avg_outflow=2,
            avg_balance=3,
            salary=Salary(employer="X", amount=100),
            loan_payments=0,
            transaction_count=n,
            monthly=[MonthlyFlow(month="2026-05", inflow=1, outflow=2)],
            flags=[StatementFlag(label="f", tone="warning", transaction_ids=["t0"])],
            transactions=[
                Transaction(id=f"t{i}", date="2026-05-01", description="d", category="c", amount=-i, balance=i)
                for i in range(n)
            ],
            application_id=7,
        )

    async with uow:
        await uow.applications.create(_app(await _applicant(uow, cipher), id=7))
        await uow.statements.save(st("s1", 2))
        await uow.statements.save(st("s2", 1))
        assert [s.id for s in await uow.statements.list_for_case(7)] == ["s2", "s1"]
        await uow.statements.save(st("s1", 3))  # re-analysed: replaced, back on top
        await uow.commit()
    async with uow:
        got = await uow.statements.list_for_case(7)
        assert [s.id for s in got] == ["s1", "s2"]
        assert got[0] == st("s1", 3)
        assert await uow.statements.get("s2") == st("s2", 1)
        assert await uow.statements.get("nope") is None


async def test_audit_add(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        await uow.audit.add(AuditEntry(application_id=None, action="x", at=datetime.now(UTC), data={"k": 1}))
        await uow.commit()
    async with uow:
        rows = (await uow.session.scalars(select(AuditLogModel))).all()
        assert [(r.action, r.data) for r in rows] == [("x", {"k": 1})]
