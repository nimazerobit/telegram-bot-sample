from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from menus.callbacks import Action, MenuCallback
from menus.layout import Menus
from menus.response import CallbackResponse, show_menu
from middlewares.user_context import UserContext


async def help_handler(
    event: Message | CallbackQuery,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse | None = None,
) -> None:
    language = context.language
    markup = menus.page(language, ("menu_feedback", Action.FEEDBACK))
    await show_menu(event, menus.i18n.markdown("help_text", language), markup, response)


async def about_handler(
    callback: CallbackQuery, context: UserContext, menus: Menus, response: CallbackResponse
) -> None:
    language = context.language
    await response.edit(menus.i18n.markdown("about_text", language), menus.page(language))


def create_router() -> Router:
    router = Router(name="information")
    router.message.register(help_handler, Command("help"), flags={"allow_unregistered": True})
    router.callback_query.register(help_handler, MenuCallback.filter(F.action == Action.HELP))
    router.callback_query.register(about_handler, MenuCallback.filter(F.action == Action.ABOUT))
    return router
