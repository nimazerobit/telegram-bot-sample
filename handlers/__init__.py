from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from handlers import about, admin, broadcast, feedback, lang, profile, start
from menus.response import CallbackResponse, private_callback
from middlewares.user_context import UserContext, UserContextMiddleware
from services.i18n import I18nService


async def group_start(message: Message, i18n: I18nService) -> None:
    language = i18n.resolve(message.from_user.language_code if message.from_user else None)
    await message.answer(i18n.get("open_private", language))


async def unknown_command(message: Message, context: UserContext, i18n: I18nService) -> None:
    await message.answer(i18n.get("command_unknown", context.language))


async def unknown_button(
    callback: CallbackQuery, response: CallbackResponse, i18n: I18nService
) -> None:
    language = i18n.resolve(callback.from_user.language_code)
    key = "button_expired" if private_callback(callback) else "open_private"
    await response.answer(i18n.get(key, language), alert=True)


def setup_routers(user_context: UserContextMiddleware) -> Router:
    root = Router(name="bot")
    root.message.register(
        group_start, CommandStart(), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP})
    )

    private = Router(name="private")
    private.message.filter(F.chat.type == ChatType.PRIVATE)
    private.callback_query.filter(private_callback)
    private.message.middleware(user_context)
    private.callback_query.middleware(user_context)
    private.include_routers(
        start.create_router(),
        profile.create_router(),
        lang.create_router(),
        about.create_router(),
        admin.create_router(),
        broadcast.create_router(),
        feedback.create_router(),
    )
    private_fallback = Router(name="private_fallback")
    private_fallback.message.register(
        unknown_command, F.text.startswith("/"), flags={"allow_unregistered": True}
    )
    private.include_router(private_fallback)

    fallback = Router(name="callback_fallback")
    fallback.callback_query.register(unknown_button)
    root.include_routers(private, fallback)
    return root
