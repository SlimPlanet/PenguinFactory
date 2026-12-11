from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import LiteralString, cast

from psycopg import AsyncConnection, sql
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from .settings import DatabaseSettings

type Connection = AsyncConnection[DictRow]


class Database:
    def __init__(self, settings: DatabaseSettings):
        self.pool = AsyncConnectionPool(
            settings.dsn.get_secret_value(),
            min_size=1,
            max_size=settings.pool_size,
            kwargs={"row_factory": dict_row},
            open=False,
        )

    @asynccontextmanager
    async def connection(self) -> AsyncGenerator[Connection]:
        async with self.pool.connection() as connection:
            yield connection

    async def migrate(self, directory: Path) -> None:
        async with self.connection() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('penguin-schema'))")
            await conn.execute("CREATE TABLE IF NOT EXISTS schema_versions (name text PRIMARY KEY)")
            cursor = await conn.execute("SELECT name FROM schema_versions")
            applied = {row["name"] for row in await cursor.fetchall()}
            for file in sorted(directory.glob("*.sql")):
                if file.name not in applied:
                    await conn.execute(sql.SQL(cast(LiteralString, file.read_text())))
                    await conn.execute("INSERT INTO schema_versions(name) VALUES (%s)", (file.name,))
