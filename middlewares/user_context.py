from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from aiogram import BaseMiddleware
from aiogram.dispatcher.flags import get_flag
from aiogram.types import CallbackQuery, Message, TelegramObject

from menus.response import CallbackResponse
from services.i18n import I18nService
from services.user_service import UserService


@dataclass(frozen=True, slots=True)
class UserContext:
    language: str
    is_admin: bool


class UserContextMiddleware(BaseMiddleware):
    def __init__(self, users: UserService, i18n: I18nService, admin_ids: frozenset[int]) -> None:
        self.users = users
        self.i18n = i18n
        self.admin_ids = admin_ids

    async def _deny(
        self,
        event: Message | CallbackQuery,
        response: CallbackResponse | None,
        key: str,
        language: str,
    ) -> None:
        text = self.i18n.get(key, language)
        if isinstance(event, Message):
            await event.answer(text)
        elif response is not None:
            await response.answer(text, alert=True)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: Message | CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        sender = event.from_user
        if sender is None:
            return None

        detected = self.i18n.resolve(sender.language_code)
        is_admin = sender.id in self.admin_ids
        user = await self.users.get_user(sender.id)

        language = self.i18n.resolve(user.language) if user else detected
        response = data.get("response")
        if get_flag(data, "admin", default=False) and not is_admin:
            await self._deny(event, response, "admin_denied", language)
            return None
        if user and user.is_blocked:
            await self._deny(event, response, "user_blocked", language)
            return None
        if user is None and not get_flag(data, "allow_unregistered", default=False):
            await self._deny(event, response, "registration_required", language)
            return None

        if user:
            if get_flag(data, "sync_profile") and (user.first_name, user.username) != (
                sender.first_name,
                sender.username,
            ):
                user, _ = await self.users.register(
                    sender.id, sender.first_name, sender.username, user.language
                )
            else:
                await self.users.update_activity(user)
        data["context"] = UserContext(language, is_admin)
        data["user"] = user
        return await handler(event, data)
