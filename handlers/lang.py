from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from database.models import User
from menus.callbacks import Action, LanguageCallback, MenuCallback, OnboardingCallback
from menus.layout import Menus
from menus.response import CallbackResponse, show_menu
from middlewares.user_context import UserContext
from services.registration_alerts import RegistrationAlerts
from services.user_service import UserService


async def settings_handler(
    event: Message | CallbackQuery,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse | None = None,
) -> None:
    language = context.language
    i18n = menus.i18n
    text = i18n.markdown(
        "settings_text",
        language,
        language=i18n.catalog(language).native_name,
        timezone=i18n.isolate(i18n.timezone.key, language),
    )
    await show_menu(event, text, menus.page(language, ("menu_lang", Action.LANGUAGE)), response)


async def language_handler(
    event: Message | CallbackQuery,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse | None = None,
) -> None:
    language = context.language
    native = menus.i18n.catalog(language).native_name
    text = menus.i18n.markdown("lang_text", language, language=native)
    await show_menu(event, text, menus.languages(language), response)


async def _select_language(
    code: str,
    user: User,
    context: UserContext,
    menus: Menus,
    users: UserService,
    response: CallbackResponse,
) -> None:
    i18n = menus.i18n
    if not i18n.supports(code):
        await response.answer(i18n.get("lang_unsupported", context.language), alert=True)
        return
    if code != user.language and not await users.update_user_language(user.telegram_id, code):
        await response.answer(i18n.get("registration_required", context.language), alert=True)
        return
    text = i18n.markdown("lang_selected", code, language=i18n.catalog(code).native_name)
    await response.edit(text, menus.languages(code))


async def select_language(
    callback: CallbackQuery,
    callback_data: LanguageCallback,
    user: User,
    context: UserContext,
    menus: Menus,
    users: UserService,
    response: CallbackResponse,
) -> None:
    await _select_language(callback_data.code, user, context, menus, users, response)


async def legacy_select_language(
    callback: CallbackQuery,
    user: User,
    context: UserContext,
    menus: Menus,
    users: UserService,
    response: CallbackResponse,
) -> None:
    await _select_language(
        (callback.data or "").removeprefix("lang_"), user, context, menus, users, response
    )


async def choose_first_language(
    callback: CallbackQuery,
    callback_data: OnboardingCallback,
    user: User | None,
    context: UserContext,
    menus: Menus,
    users: UserService,
    response: CallbackResponse,
    registration_alerts: RegistrationAlerts,
) -> None:
    i18n = menus.i18n
    code = callback_data.code
    if user is not None or not i18n.supports(code):
        key = "button_expired" if user is not None else "lang_unsupported"
        await response.answer(i18n.get(key, context.language), alert=True)
        return
    await response.answer()
    sender = callback.from_user
    user, created = await users.register(sender.id, sender.first_name, sender.username, code)
    language = i18n.resolve(user.language)
    name = i18n.isolate(user.first_name, language)
    text = i18n.markdown("start_welcome", language, first_name=name)
    if created:
        text = i18n.markdown("register_success", language) + "\n\n" + text
    try:
        await response.edit(text, menus.main(language, admin=context.is_admin))
    finally:
        if created:
            await registration_alerts.notify(callback.bot, sender, user, i18n)


def create_router() -> Router:
    router = Router(name="settings")
    router.message.register(settings_handler, Command("settings"))
    router.message.register(language_handler, Command("language"))
    router.callback_query.register(
        settings_handler, MenuCallback.filter(F.action == Action.SETTINGS)
    )
    router.callback_query.register(
        language_handler, MenuCallback.filter(F.action == Action.LANGUAGE)
    )
    router.callback_query.register(
        choose_first_language, OnboardingCallback.filter(), flags={"allow_unregistered": True}
    )
    router.callback_query.register(select_language, LanguageCallback.filter())
    router.callback_query.register(legacy_select_language, F.data.startswith("lang_"))
    return router
