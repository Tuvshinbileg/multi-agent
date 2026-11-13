import logging
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

# Tests never touch the developer's .env database or keys.
os.environ.update(
    APP_ENV="test",
    REGISTER_ENC_KEY=Fernet.generate_key().decode(),
    REGISTER_HASH_KEY="test-hash-key",
    LLM_API_KEY="",
    ANTHROPIC_API_KEY="",
    LANGSMITH_TRACING="false",
)

ALEMBIC_INI = str(Path(__file__).resolve().parents[1] / "alembic.ini")

# Every DB-backed test runs on SQLite; the Postgres variant is marked `postgres` (deselected by default):
#   docker compose up -d db && uv run pytest -m postgres
DB_BACKENDS = ["sqlite", pytest.param("postgres", marks=pytest.mark.postgres)]


def _migrate(url: str) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(ALEMBIC_INI)
    cfg.set_main_option("sqlalchemy.url", url)
    loggers = [lg for lg in logging.Logger.manager.loggerDict.values() if isinstance(lg, logging.Logger)]
    enabled = [lg for lg in loggers if not lg.disabled]
    command.upgrade(cfg, "head")
    # env.py's fileConfig() disables existing loggers (e.g. los.agent); log-asserting tests need them back.
    for lg in enabled:
        lg.disabled = False


class PostgresServer:
    """The test Postgres (TEST_POSTGRES_URL, else the DB_BACKEND=postgres settings). Each test gets its own database,
    cloned from a template migrated once per session, and dropped afterwards."""

    def __init__(self, url: str):
        from sqlalchemy.engine import make_url

        self.url = make_url(url)
        self.template: str | None = None

    def _admin(self):  # type: ignore[no-untyped-def]
        import psycopg

        u = self.url
        return psycopg.connect(
            host=u.host, port=u.port, user=u.username, password=u.password, dbname=u.database,
            autocommit=True, connect_timeout=3,
        )  # fmt: skip

    def reachable(self) -> bool:
        try:
            self._admin().close()
        except Exception:
            return False
        return True

    def url_for(self, name: str) -> str:
        return self.url.set(database=name).render_as_string(hide_password=False)

    def create(self, *, template: str | None = None) -> str:
        name = f"los_test_{uuid.uuid4().hex[:12]}"
        with self._admin() as conn:
            conn.execute(f'CREATE DATABASE "{name}"' + (f' TEMPLATE "{template}"' if template else ""))
        return name

    def drop(self, name: str) -> None:
        with self._admin() as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')

    def migrated(self) -> str:
        """A fresh database at Alembic head (a copy of the session's template)."""
        if self.template is None:
            name = self.create()
            try:
                _migrate(self.url_for(name))
            except BaseException:
                self.drop(name)
                raise
            self.template = name
        return self.create(template=self.template)


@pytest.fixture(scope="session")
def postgres_server() -> Iterator[PostgresServer]:
    from src.config.settings import AppSettings

    url = os.environ.get("TEST_POSTGRES_URL") or AppSettings(DB_BACKEND="postgres", DATABASE_URL=None).database_url  # type: ignore[call-arg]
    server = PostgresServer(url)
    if not server.reachable():
        pytest.skip(f"Postgres not reachable at {server.url.host}:{server.url.port} (docker compose up -d db)")
    yield server
    if server.template:
        server.drop(server.template)


@pytest.fixture
def postgres_url(postgres_server: PostgresServer) -> Iterator[str]:
    """An empty, fresh Postgres database."""
    name = postgres_server.create()
    yield postgres_server.url_for(name)
    postgres_server.drop(name)


@pytest.fixture
def sqlite_url(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"


@pytest.fixture(params=DB_BACKENDS)
def db_backend(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def migrated_url(db_backend: str, request: pytest.FixtureRequest) -> Iterator[str]:
    """A database at Alembic head, fresh per test: SQLite in tmp_path, or a new Postgres database."""
    if db_backend == "sqlite":
        url = request.getfixturevalue("sqlite_url")
        _migrate(url)
        yield url
        return
    server: PostgresServer = request.getfixturevalue("postgres_server")
    name = server.migrated()
    yield server.url_for(name)
    server.drop(name)


@pytest.fixture
async def app(migrated_url: str, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[object]:
    from src.config.settings import get_settings

    monkeypatch.setenv("DATABASE_URL", migrated_url)
    get_settings.cache_clear()
    from src.main import create_app

    app = create_app()
    yield app
    # ASGITransport doesn't run the lifespan: close the pool here (Postgres drops the database next).
    await app.state.container.database().dispose()
    get_settings.cache_clear()


@pytest.fixture
async def client(app: object) -> AsyncIterator[object]:
    import httpx

    transport = httpx.ASGITransport(app=app)  # type: ignore[arg-type]
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
