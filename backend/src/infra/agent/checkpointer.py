"""LangGraph checkpointer on the app's own database (settings.checkpointer_conn).

sqlite: a file path (or ":memory:") → AsyncSqliteSaver · postgres: a psycopg URL → AsyncPostgresSaver on a pool.
Chat history lives only in these tables (docs/backend-plan.md §6); retention policy applies to them too.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver


def is_postgres(conn: str) -> bool:
    return conn.startswith(("postgresql://", "postgres://"))


@asynccontextmanager
async def open_checkpointer(conn: str, *, pool_size: int = 10) -> AsyncIterator[BaseCheckpointSaver[Any]]:
    """Opens the saver, creates its tables if needed (setup is idempotent) and closes it on exit."""
    if is_postgres(conn):
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import AsyncConnectionPool

        async with AsyncConnectionPool(
            conn,
            max_size=pool_size,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        ) as pool:
            pg = AsyncPostgresSaver(pool)  # type: ignore[arg-type]
            await pg.setup()
            yield pg
        return

    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    if conn != ":memory:":
        Path(conn).parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(conn) as lite:
        await lite.setup()
        yield lite
