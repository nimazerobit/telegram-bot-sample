import logging
from collections import Counter

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from config.settings import MAX_TELEGRAM_ID, Settings
from handlers.admin_tools import ADMIN_ONLY, admin_callback, register_tools
from menus.callbacks import Action, MenuCallback
from menus.layout import Menus
from menus.response import CallbackResponse, show_menu
from middlewares.user_context import UserContext
from services.registration_alerts import RegistrationAlerts
from services.user_service import UserService

logger = logging.getLogger(__name__)


class AdminFlow(StatesGroup):
    target = State()


async def admin_handler(
    event: Message | CallbackQuery,
    state: FSMContext,
    context: UserContext,
    menus: Menus,
    users: UserService,
    registration_alerts: RegistrationAlerts,
    response: CallbackResponse | None = None,
) -> None:
    await state.clear()
    i18n = menus.i18n
    language = context.language
    counts: Counter[str] = Counter()
    for code, count in (await users.get_counts_by_language()).items():
        counts[i18n.resolve(code)] += count
    lines = [
        i18n.get(
            "admin_language_count",
            language,
            language_name=i18n.isolate(i18n.catalog(code).native_name, language),
            count=i18n.isolate(i18n.number(counts[code], language), language),
        )
        for code in i18n.languages()
    ]
    text = i18n.markdown(
        "admin_stats",
        language,
        total=i18n.isolate(i18n.number(counts.total(), language), language),
        counts="\n".join(lines),
    )
    enabled = await registration_alerts.enabled(event.from_user.id)
    toggle = (
        ("alerts_turn_off", Action.ALERT_OFF) if enabled else ("alerts_turn_on", Action.ALERT_ON)
    )
    markup = menus.page(
        language,
        ("admin_block", Action.ADMIN_BLOCK),
        ("admin_unblock", Action.ADMIN_UNBLOCK),
        ("admin_ping", Action.PING),
        ("admin_reload", Action.RELOAD_LANGUAGES),
        toggle,
        ("data_controls", Action.DATA_CONTROLS),
    )
    await show_menu(event, text, markup, response)


async def open_moderation(
    callback: CallbackQuery,
    callback_data: MenuCallback,
    state: FSMContext,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse,
) -> None:
    await response.answer()
    blocked = callback_data.action == Action.ADMIN_BLOCK
    await state.set_data({"blocked": blocked})
    await state.set_state(AdminFlow.target)
    language = context.language
    text = menus.i18n.markdown(
        "admin_target_block" if blocked else "admin_target_unblock", language
    )
    await response.edit(text, menus.page(language, parent=Action.ADMIN))


async def moderate_user(
    message: Message,
    state: FSMContext,
    context: UserContext,
    menus: Menus,
    users: UserService,
    settings: Settings,
) -> None:
    language = context.language
    i18n = menus.i18n
    raw = (message.text or "").strip()
    if not raw.isdecimal() or len(raw) > 16 or not 1 <= int(raw) <= MAX_TELEGRAM_ID:
        await message.answer(i18n.get("admin_invalid_id", language))
        return
    target = int(raw)
    blocked = (await state.get_data())["blocked"]
    if blocked and target in settings.admin_ids:
        await message.answer(i18n.get("admin_protected", language))
        return
    if not await users.set_blocked(target, blocked):
        await message.answer(i18n.get("admin_user_missing", language))
        return

    await state.clear()
    logger.info(
        "Moderation action applied",
        extra={
            "fields": {"admin_id": message.from_user.id, "target_id": target, "blocked": blocked}
        },
    )
    text = i18n.markdown(
        "admin_blocked" if blocked else "admin_unblocked",
        language,
        user_id=i18n.isolate(str(target), language),
    )
    await message.answer(
        text, parse_mode="MarkdownV2", reply_markup=menus.page(language, parent=Action.ADMIN)
    )


def create_router() -> Router:
    router = Router(name="admin")
    router.message.register(admin_handler, Command("admin"), flags=ADMIN_ONLY.copy())
    admin_callback(router, admin_handler, Action.ADMIN)
    admin_callback(router, open_moderation, Action.ADMIN_BLOCK, Action.ADMIN_UNBLOCK)
    register_tools(router)
    router.message.register(
        moderate_user, AdminFlow.target, F.text & ~F.text.startswith("/"), flags=ADMIN_ONLY.copy()
    )
    router.message.register(
        moderate_user, AdminFlow.target, F.text.is_(None), flags=ADMIN_ONLY.copy()
    )
    return router
