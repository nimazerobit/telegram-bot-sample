from datetime import timedelta

from database.models import User
from database.repositories.user_repository import UserRepository, utc_now


class UserService:
    def __init__(self, repository: UserRepository, activity_interval_seconds: int) -> None:
        self.repository = repository
        self.interval = timedelta(seconds=activity_interval_seconds)

    async def register(
        self, telegram_id: int, first_name: str, username: str | None, language: str
    ) -> tuple[User, bool]:
        return await self.repository.register(telegram_id, first_name, username, language)

    async def get_user(self, telegram_id: int) -> User | None:
        return await self.repository.get_by_id(telegram_id)

    async def update_activity(self, user: User) -> None:
        now = utc_now()
        before = now - self.interval
        if user.last_seen_at < before:
            if (
                seen_at := await self.repository.touch(user.telegram_id, before=before, now=now)
            ) is not None:
                user.last_seen_at = seen_at

    async def update_user_language(self, telegram_id: int, language: str) -> bool:
        return await self.repository.update_language(telegram_id, language)

    async def set_blocked(self, telegram_id: int, blocked: bool) -> bool:
        return await self.repository.set_blocked(telegram_id, blocked)

    async def get_user_count(self) -> int:
        return await self.repository.count_all_users()

    async def get_user_count_by_language(self, language: str) -> int:
        return await self.repository.count_users_by_language(language)

    async def get_counts_by_language(self) -> dict[str, int]:
        return await self.repository.counts_by_language()
