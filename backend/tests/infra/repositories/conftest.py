from collections.abc import AsyncIterator

import pytest

from src.infra.database.alchemist.session import Database
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.security.register_cipher import FernetRegisterCipher
from tests.infra.repositories.a1_support import make_cipher, make_uow, open_database


@pytest.fixture
async def database(migrated_url: str) -> AsyncIterator[Database]:
    async with open_database(migrated_url) as db:
        yield db


@pytest.fixture
def uow(database: Database) -> SqlAlchemyUnitOfWork:
    return make_uow(database)


@pytest.fixture
def cipher() -> FernetRegisterCipher:
    return make_cipher()
