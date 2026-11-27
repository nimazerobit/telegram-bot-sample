import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.methods import SendMessage
from aiogram.types import User as TelegramUser
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from database.db import Database
from database.models import User
from database.models.user import registration_alerts as preferences
from services.i18n import I18nService

logger = logging.getLogger(__name__)


class RegistrationAlerts:
    def __init__(self, database: Database, admin_ids: frozenset[int]) -> None:
        self.database = database
        self.admin_ids = admin_ids

    async def enabled(self, admin_id: int) -> bool:
        async with self.database.sessions() as session:
            return (
                await session.scalar(
                    select(preferences.c.admin_id).where(preferences.c.admin_id == admin_id)
                )
            ) is not None

    async def set_enabled(self, admin_id: int, enabled: bool) -> None:
        insert = (
            postgres_insert if self.database.engine.dialect.name == "postgresql" else sqlite_insert
        )
        statement = (
            insert(preferences).values(admin_id=admin_id).on_conflict_do_nothing()
            if enabled
            else delete(preferences).where(preferences.c.admin_id == admin_id)
        )
        async with self.database.sessions.begin() as session:
            await session.execute(statement)

    async def notify(self, bot: Bot, sender: TelegramUser, user: User, i18n: I18nService) -> None:
        if not self.admin_ids:
            return
        recipients = (
            select(User.telegram_id, User.language)
            .join(preferences, preferences.c.admin_id == User.telegram_id)
            .where(User.telegram_id.in_(self.admin_ids), User.is_blocked.is_(False))
        )
        async with self.database.sessions() as session:
            admins = (await session.execute(recipients)).all()

        async def send(admin_id: int, locale: str) -> None:
            text = i18n.get(
                "registration_alert",
                locale,
                user_id=user.telegram_id,
                name=sender.full_name,
                joined_at=i18n.date(user.joined_at, locale),
            )
            if sender.username:
                text += "\n" + i18n.get("registration_username", locale, username=sender.username)
            try:
                await bot(
                    SendMessage(chat_id=admin_id, text=text, protect_content=True),
                    request_timeout=5,
                )
            except TelegramAPIError:
                logger.warning("Registration notification could not be delivered")

        await asyncio.gather(*(send(admin_id, locale) for admin_id, locale in admins))
