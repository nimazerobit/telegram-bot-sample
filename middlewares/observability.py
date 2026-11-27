import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Any

from aiogram import BaseMiddleware, Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from aiogram.methods import GetUpdates, Response, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import TelegramObject, Update

from config.logging import update_id
from menus.response import private_callback
from services.i18n import I18nService

logger = logging.getLogger(__name__)


class PollingReadinessMiddleware(BaseRequestMiddleware):
    """Record the first successful poll without issuing an extra Telegram request."""

    def __init__(self) -> None:
        self.confirmed = False

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        result = await make_request(bot, method)
        if not self.confirmed and isinstance(method, GetUpdates):
            self.confirmed = True
            logger.info("Telegram polling confirmed")
        return result


class UpdateLoggingMiddleware(BaseMiddleware):
    def __init__(self, i18n: I18nService, slow_update_ms: int) -> None:
        self.i18n = i18n
        self.slow_update_ms = slow_update_ms

    async def _notify(self, event: Update, data: dict[str, Any]) -> None:
        message = event.message
        callback = event.callback_query
        if message and message.chat.type == ChatType.PRIVATE and message.from_user:
            sender = message.from_user
        elif callback and private_callback(callback):
            sender = callback.from_user
        else:
            return
        message = self.i18n.get("generic_error", self.i18n.resolve(sender.language_code))
        try:
            await data["bot"].send_message(sender.id, message)
        except TelegramAPIError as exc:
            logger.warning(
                "Error message could not be delivered",
                extra={"fields": {"error_type": type(exc).__name__}},
            )

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: Update,
        data: dict[str, Any],
    ) -> Any:
        token = update_id.set(event.update_id)
        started = perf_counter()
        fields = {"update_type": event.event_type}
        try:
            return await handler(event, data)
        except TelegramForbiddenError:
            logger.info("Telegram denied delivery", extra={"fields": fields})
            return None
        except Exception:
            logger.exception("Update failed", extra={"fields": fields})
            await self._notify(event, data)
            return None
        finally:
            fields["duration_ms"] = round((perf_counter() - started) * 1000, 1)
            if fields["duration_ms"] >= self.slow_update_ms:
                logger.warning("Slow update", extra={"fields": fields})
            else:
                logger.debug("Update processed", extra={"fields": fields})
            update_id.reset(token)
