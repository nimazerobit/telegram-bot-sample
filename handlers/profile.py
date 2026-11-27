from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, CopyTextButton, InlineKeyboardButton, Message

from database.models import User
from menus.callbacks import Action, MenuCallback
from menus.layout import Menus
from menus.response import CallbackResponse, show_menu
from middlewares.user_context import UserContext


async def profile_handler(
    event: Message | CallbackQuery,
    user: User,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse | None = None,
) -> None:
    i18n = menus.i18n
    language = context.language
    text = i18n.markdown(
        "profile_info",
        language,
        telegram_id=i18n.isolate(str(user.telegram_id), language),
        first_name=i18n.isolate(user.first_name, language),
        joined_at=i18n.isolate(i18n.date(user.joined_at, language), language),
        last_seen_at=i18n.isolate(i18n.date(user.last_seen_at, language), language),
    )
    markup = menus.page(language)
    markup.inline_keyboard.insert(
        0,
        [
            InlineKeyboardButton(
                text=i18n.get("copy_id", language),
                copy_text=CopyTextButton(text=str(user.telegram_id)),
            )
        ],
    )
    await show_menu(event, text, markup, response)


def create_router() -> Router:
    router = Router(name="profile")
    router.message.register(profile_handler, Command("profile"))
    router.callback_query.register(profile_handler, MenuCallback.filter(F.action == Action.PROFILE))
    return router
