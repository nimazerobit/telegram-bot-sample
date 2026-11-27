from datetime import UTC, datetime

from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import User


def utc_now() -> datetime:
    """Store UTC timestamps in the original timezone-naive database columns."""
    return datetime.now(UTC).replace(tzinfo=None)


class UserRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], dialect: str) -> None:
        self.sessions = sessions
        self.insert = postgres_insert if dialect == "postgresql" else sqlite_insert

    async def get_by_id(self, telegram_id: int) -> User | None:
        async with self.sessions() as session:
            return await session.get(User, telegram_id)

    async def register(
        self, telegram_id: int, first_name: str, username: str | None, language: str
    ) -> tuple[User, bool]:
        now = utc_now()
        insert = (
            self.insert(User)
            .values(
                telegram_id=telegram_id,
                first_name=first_name,
                username=username,
                language=language,
                joined_at=now,
                last_seen_at=now,
            )
            .on_conflict_do_nothing(index_elements=[User.telegram_id])
            .returning(User)
        )
        # Keep the conflict check and refresh in one transaction and preserve saved preferences.
        async with self.sessions.begin() as session:
            registered = (await session.scalars(insert)).one_or_none()
            if registered is not None:
                return registered, True
            refresh = (
                update(User)
                .where(User.telegram_id == telegram_id)
                .values(
                    first_name=first_name,
                    username=username,
                    last_seen_at=case((User.last_seen_at < now, now), else_=User.last_seen_at),
                )
                .returning(User)
            )
            return (await session.scalars(refresh)).one(), False

    async def touch(self, telegram_id: int, *, before: datetime, now: datetime) -> datetime | None:
        statement = (
            update(User)
            .where(User.telegram_id == telegram_id, User.last_seen_at < before)
            .values(last_seen_at=now)
            .returning(User.last_seen_at)
        )
        async with self.sessions.begin() as session:
            return await session.scalar(statement)

    async def update_language(self, telegram_id: int, language: str) -> bool:
        return await self._update_user(telegram_id, language=language)

    async def set_blocked(self, telegram_id: int, blocked: bool) -> bool:
        return await self._update_user(telegram_id, is_blocked=blocked)

    async def _update_user(self, telegram_id: int, **values: str | bool) -> bool:
        statement = (
            update(User)
            .where(User.telegram_id == telegram_id)
            .values(**values)
            .returning(User.telegram_id)
        )
        async with self.sessions.begin() as session:
            return (await session.scalar(statement)) is not None

    async def count_all_users(self) -> int:
        async with self.sessions() as session:
            return int(await session.scalar(select(func.count()).select_from(User)) or 0)

    async def count_users_by_language(self, language: str) -> int:
        statement = select(func.count()).select_from(User).where(User.language == language)
        async with self.sessions() as session:
            return int(await session.scalar(statement) or 0)

    async def counts_by_language(self) -> dict[str, int]:
        statement = select(User.language, func.count()).group_by(User.language)
        async with self.sessions() as session:
            return {language: count for language, count in await session.execute(statement)}
