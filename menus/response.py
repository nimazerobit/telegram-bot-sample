import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, TelegramObject

logger = logging.getLogger(__name__)
UNEDITABLE = (
    "message to edit not found",
    "message can't be edited",
    "message cannot be edited",
    "message is inaccessible",
)


def private_callback(query: CallbackQuery) -> bool:
    return (
        query.message is not None
        and query.message.chat.type == ChatType.PRIVATE
        and query.message.chat.id == query.from_user.id
    )


class CallbackResponse:
    def __init__(self, query: CallbackQuery) -> None:
        self.query = query
        self.answered = False

    async def answer(self, text: str | None = None, *, alert: bool = False) -> None:
        if self.answered:
            return
        self.answered = True
        try:
            await self.query.answer(text=text, show_alert=alert)
        except TelegramAPIError as exc:
            logger.debug(
                "Callback could not be acknowledged",
                extra={"fields": {"error_type": type(exc).__name__}},
            )

    async def edit(self, text: str, markup: InlineKeyboardMarkup) -> None:
        await self.answer()
        if not private_callback(self.query):
            return
        message = self.query.message
        if isinstance(message, Message):
            if message.text == text and message.reply_markup == markup:
                return
            try:
                await message.edit_text(text, parse_mode="MarkdownV2", reply_markup=markup)
                return
            except TelegramBadRequest as exc:
                description = exc.message.lower()
                if "message is not modified" in description:
                    return
                if not any(reason in description for reason in UNEDITABLE):
                    raise
        logger.debug("Replacing inaccessible menu")
        await self.query.bot.send_message(
            self.query.from_user.id, text, parse_mode="MarkdownV2", reply_markup=markup
        )


class CallbackMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: CallbackQuery,
        data: dict[str, Any],
    ) -> Any:
        response = CallbackResponse(event)
        data["response"] = response
        try:
            return await handler(event, data)
        finally:
            await response.answer()


async def show_menu(
    event: Message | CallbackQuery,
    text: str,
    markup: InlineKeyboardMarkup,
    response: CallbackResponse | None = None,
) -> None:
    if isinstance(event, Message):
        await event.answer(text, parse_mode="MarkdownV2", reply_markup=markup)
    else:
        if response is None:
            raise RuntimeError("Callback middleware did not provide a response")
        await response.edit(text, markup)
