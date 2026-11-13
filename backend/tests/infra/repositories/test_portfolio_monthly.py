"""Portfolio reads the book figures in portfolio_monthly (seeded with the mock's PORTFOLIO)."""

from scripts.seed import PORTFOLIO, seed
from src.infra.database.alchemist.models import PortfolioMonthModel
from src.infra.database.alchemist.session import Database
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.security.register_cipher import FernetRegisterCipher


async def test_seeded_portfolio_is_the_mock(
    database: Database, cipher: FernetRegisterCipher, uow: SqlAlchemyUnitOfWork
) -> None:
    report = await seed(database, cipher)
    assert report.portfolio_months == len(PORTFOLIO)
    async with uow:
        stats = await uow.applications.portfolio(6)
    assert stats.months == [m for m, *_ in PORTFOLIO]
    assert stats.disbursed_mln == [d for _, d, _, _ in PORTFOLIO]
    assert stats.counts == [c for _, _, c, _ in PORTFOLIO]
    assert stats.npl_pct == [n for *_, n in PORTFOLIO]


async def test_window_is_the_latest_months_oldest_first(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        for i, month in enumerate(["2026-01", "2026-03", "2026-02"]):
            uow.session.add(PortfolioMonthModel(month=month, disbursed_mln=i, count=i, npl_pct=0.0))
        await uow.session.flush()
        stats = await uow.applications.portfolio(2)
    assert stats.months == ["2026-02", "2026-03"]


async def test_empty_table_falls_back_to_applications(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        stats = await uow.applications.portfolio(3)
    assert len(stats.months) == 3 and stats.counts == [0, 0, 0]
