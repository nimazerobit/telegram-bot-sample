from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database.models import User
from menus.callbacks import Action, MenuCallback
from menus.layout import Menus
from menus.response import CallbackResponse
from middlewares.user_context import UserContext


async def start_handler(
    message: Message, state: FSMContext, user: User | None, context: UserContext, menus: Menus
) -> None:
    await state.clear()
    language = context.language
    i18n = menus.i18n
    if user is None:
        await message.answer(
            i18n.markdown("choose_language", language),
            parse_mode="MarkdownV2",
            reply_markup=menus.languages(None),
        )
        return
    name = i18n.isolate(user.first_name, language)
    welcome = i18n.markdown("start_welcome", language, first_name=name)
    await message.answer(
        welcome, parse_mode="MarkdownV2", reply_markup=menus.main(language, admin=context.is_admin)
    )


async def home_handler(
    callback: CallbackQuery,
    state: FSMContext,
    user: User,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse,
) -> None:
    await state.clear()
    name = menus.i18n.isolate(user.first_name, context.language)
    text = menus.i18n.markdown("start_welcome", context.language, first_name=name)
    await response.edit(text, menus.main(context.language, admin=context.is_admin))


async def cancel_handler(
    message: Message, state: FSMContext, context: UserContext, menus: Menus
) -> None:
    await state.clear()
    await message.answer(
        menus.i18n.markdown("flow_cancelled", context.language),
        parse_mode="MarkdownV2",
        reply_markup=menus.main(context.language, admin=context.is_admin),
    )


async def cancel_button(
    callback: CallbackQuery,
    state: FSMContext,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse,
) -> None:
    await state.clear()
    await response.edit(
        menus.i18n.markdown("flow_cancelled", context.language),
        menus.main(context.language, admin=context.is_admin),
    )


def create_router() -> Router:
    router = Router(name="start")
    router.message.register(
        start_handler, CommandStart(), flags={"allow_unregistered": True, "sync_profile": True}
    )
    router.message.register(cancel_handler, Command("cancel"))
    router.callback_query.register(home_handler, MenuCallback.filter(F.action == Action.MAIN))
    router.callback_query.register(cancel_button, MenuCallback.filter(F.action == Action.CANCEL))
    return router
