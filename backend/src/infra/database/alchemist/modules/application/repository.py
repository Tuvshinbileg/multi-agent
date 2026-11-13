from datetime import date
from typing import cast

from sqlalchemy import Select, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.modules.application.entity import (
    Application,
    ApplicationFilter,
    ApplicationSummary,
    PortfolioStats,
)
from src.domain.modules.application.exceptions import ApplicationNotFoundError
from src.domain.modules.application.repository import IApplicationRepository
from src.domain.shared.codes import EmploymentType, LoanType, Status
from src.infra.database.alchemist.models import ApplicantModel, ApplicationModel, PortfolioMonthModel


def to_application(m: ApplicationModel) -> Application:
    return Application(
        id=m.id,
        applicant_id=m.applicant_id,
        loan_type=cast(LoanType, m.loan_type),
        amount=m.amount,
        term_months=m.term_months,
        status=cast(Status, m.status),
        submitted_at=m.submitted_at,
        employment_type=cast(EmploymentType, m.employment_type),
        monthly_income=m.monthly_income,
    )


_FULL_NAME = ApplicantModel.last_name + " " + ApplicantModel.first_name


def _summary_query() -> Select[ApplicationModel, str]:
    return (
        select(ApplicationModel, _FULL_NAME)
        .join(ApplicantModel, ApplicantModel.id == ApplicationModel.applicant_id)
        .order_by(ApplicationModel.submitted_at.desc(), ApplicationModel.id.desc())
    )


def _to_summary(m: ApplicationModel, name: str) -> ApplicationSummary:
    return ApplicationSummary(
        id=m.id,
        applicant_id=m.applicant_id,
        applicant_name=name,
        loan_type=cast(LoanType, m.loan_type),
        amount=m.amount,
        term_months=m.term_months,
        status=cast(Status, m.status),
        submitted_at=m.submitted_at,
    )


def _month(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _month_window(end: date, months: int) -> list[str]:
    """The `months` calendar months ending with end's month, oldest first."""
    y, m = end.year, end.month
    out: list[str] = []
    for _ in range(months):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


class ApplicationRepository(IApplicationRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get(self, application_id: int) -> Application | None:
        m = await self._session.get(ApplicationModel, application_id)
        return to_application(m) if m else None

    async def search(self, flt: ApplicationFilter) -> list[ApplicationSummary]:
        q = _summary_query()
        if flt.status:
            q = q.where(ApplicationModel.status.in_(flt.status))
        if flt.loan_type:
            q = q.where(ApplicationModel.loan_type.in_(flt.loan_type))
        if flt.submitted_from:
            q = q.where(ApplicationModel.submitted_at >= flt.submitted_from)
        if flt.submitted_to:
            q = q.where(ApplicationModel.submitted_at <= flt.submitted_to)
        text = (flt.query or "").strip()
        if text:
            # lower() is Unicode-aware on both engines (SQLite: overridden in session.py).
            conds = [
                _FULL_NAME.contains(text, autoescape=True),
                func.lower(_FULL_NAME).contains(text.lower(), autoescape=True),
            ]
            digits = text.lstrip("#")
            if digits.isdigit():
                conds.append(ApplicationModel.id == int(digits))
            q = q.where(or_(*conds))
        q = q.limit(flt.limit).offset(flt.offset)
        rows = (await self._session.execute(q)).all()
        return [_to_summary(m, name) for m, name in rows]

    async def list_for_applicant(self, applicant_id: int, *, exclude_id: int | None = None) -> list[ApplicationSummary]:
        q = _summary_query().where(ApplicationModel.applicant_id == applicant_id)
        if exclude_id is not None:
            q = q.where(ApplicationModel.id != exclude_id)
        rows = (await self._session.execute(q)).all()
        return [_to_summary(m, name) for m, name in rows]

    async def create(self, application: Application) -> Application:
        m = ApplicationModel(
            applicant_id=application.applicant_id,
            loan_type=application.loan_type,
            amount=application.amount,
            term_months=application.term_months,
            status=application.status,
            employment_type=application.employment_type,
            monthly_income=application.monthly_income,
            submitted_at=application.submitted_at,
        )
        if application.id is not None:  # seed keeps the demo ids
            m.id = application.id
        self._session.add(m)
        await self._session.flush()
        if application.id is not None and self._session.get_bind().dialect.name == "postgresql":
            # An explicit id doesn't move the Postgres sequence (SQLite's AUTOINCREMENT does): keep them in step.
            await self._session.execute(
                text("SELECT setval(pg_get_serial_sequence('applications', 'id'), (SELECT MAX(id) FROM applications))")
            )
        return to_application(m)

    async def set_status(self, application_id: int, status: Status) -> None:
        res = await self._session.execute(
            update(ApplicationModel).where(ApplicationModel.id == application_id).values(status=status)
        )
        if res.rowcount == 0:  # type: ignore[attr-defined]
            raise ApplicationNotFoundError("not found")

    async def portfolio(self, months: int = 6) -> PortfolioStats:
        """The last `months` months of book figures (`portfolio_monthly`, from core banking / the seed).

        Falls back to summing this system's own disbursed applications when that table is empty.
        """
        book = (
            await self._session.scalars(
                select(PortfolioMonthModel).order_by(PortfolioMonthModel.month.desc()).limit(max(months, 1))
            )
        ).all()
        if book:
            rows_asc = list(reversed(book))
            return PortfolioStats(
                months=[r.month for r in rows_asc],
                disbursed_mln=[r.disbursed_mln for r in rows_asc],
                counts=[r.count for r in rows_asc],
                npl_pct=[r.npl_pct for r in rows_asc],
            )
        return await self._portfolio_from_applications(months)

    async def _portfolio_from_applications(self, months: int) -> PortfolioStats:
        """Disbursements per month over the window ending with the latest activity month.

        npl_pct: share (by amount) of the loans disbursed up to each month's end whose borrower has an
        overdue loan now — a proxy until loan performance comes from core banking.
        """
        latest = await self._session.scalar(
            select(func.max(func.coalesce(ApplicationModel.disbursed_at, ApplicationModel.submitted_at)))
        )
        end = latest if isinstance(latest, date) else date.fromisoformat(latest) if latest else date.today()
        window = _month_window(end, max(months, 1))
        rows = (
            await self._session.execute(
                select(ApplicationModel.disbursed_at, ApplicationModel.amount, ApplicantModel.overdue_loans)
                .join(ApplicantModel, ApplicantModel.id == ApplicationModel.applicant_id)
                .where(ApplicationModel.disbursed_at.is_not(None))
            )
        ).all()
        disbursed = dict.fromkeys(window, 0)
        counts = dict.fromkeys(window, 0)
        npl: list[float] = []
        for month in window:
            book = bad = 0
            for d, amount, overdue in rows:
                key = _month(cast(date, d))
                if key == month:
                    disbursed[month] += amount
                    counts[month] += 1
                if key <= month:
                    book += amount
                    bad += amount if overdue > 0 else 0
            npl.append(round(bad / book * 100, 1) if book else 0.0)
        return PortfolioStats(
            months=window,
            disbursed_mln=[round(disbursed[m] / 1_000_000, 1) for m in window],
            counts=[counts[m] for m in window],
            npl_pct=npl,
        )
