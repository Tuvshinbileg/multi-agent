"""Shared helpers for A1 tests (repositories, services, API): a migrated SQLite database and the demo seed."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from src.infra.database.alchemist.session import Database
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.security.register_cipher import FernetRegisterCipher


def make_cipher() -> FernetRegisterCipher:
    return FernetRegisterCipher(os.environ["REGISTER_ENC_KEY"], os.environ["REGISTER_HASH_KEY"])


@asynccontextmanager
async def open_database(url: str) -> AsyncIterator[Database]:
    db = Database(url)
    try:
        yield db
    finally:
        await db.dispose()


def make_uow(db: Database) -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(db.session_factory)
