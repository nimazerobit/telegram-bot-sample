from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config.settings import Settings


class Database:
    def __init__(self, settings: Settings) -> None:
        sqlite = settings.database_url.startswith("sqlite+aiosqlite:")
        options = (
            {"connect_args": {"timeout": 5}}
            if sqlite
            else {"connect_args": {"server_settings": {"timezone": "GMT"}}, "pool_pre_ping": True}
        )
        self.engine: AsyncEngine = create_async_engine(
            settings.database_url, hide_parameters=True, **options
        )
        self.sessions = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)
        if sqlite:
            event.listen(self.engine.sync_engine, "connect", self._enable_foreign_keys)

    @staticmethod
    def _enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    async def prepare(self) -> None:
        if self.engine.dialect.name == "sqlite" and self.engine.url.database != ":memory:":
            async with self.engine.connect() as connection:
                await connection.exec_driver_sql("PRAGMA journal_mode=WAL")

    async def close(self) -> None:
        await self.engine.dispose()
