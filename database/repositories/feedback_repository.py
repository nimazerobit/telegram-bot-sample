from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database.models import Feedback


class FeedbackRepository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], dialect: str) -> None:
        self.sessions = sessions
        self.insert = postgres_insert if dialect == "postgresql" else sqlite_insert

    async def submit(self, request_id: str, telegram_id: int, body: str) -> None:
        statement = (
            self.insert(Feedback)
            .values(request_id=request_id, telegram_id=telegram_id, body=body)
            .on_conflict_do_nothing(index_elements=[Feedback.request_id])
        )
        async with self.sessions.begin() as session:
            await session.execute(statement)
