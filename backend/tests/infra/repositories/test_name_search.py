"""Name search is case-insensitive for Cyrillic on SQLite too (lower() is overridden on connect)."""

from scripts.seed import seed
from src.domain.modules.application.entity import ApplicationFilter
from src.infra.database.alchemist.session import Database
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.security.register_cipher import FernetRegisterCipher


async def test_cyrillic_search_ignores_case(
    database: Database, cipher: FernetRegisterCipher, uow: SqlAlchemyUnitOfWork
) -> None:
    await seed(database, cipher)
    async with uow:
        lower = await uow.applications.search(ApplicationFilter(query="бат"))
        upper = await uow.applications.search(ApplicationFilter(query="БАТ"))
    names = {r.applicant_name for r in lower}
    assert any(n.startswith("Батсүх") for n in names) and any("Мөнхбат" in n for n in names)
    assert {r.id for r in lower} == {r.id for r in upper}
