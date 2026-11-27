"""Operational tools reached from the private Admin menu."""

import asyncio
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message

from database.db import Database
from menus.callbacks import Action, MenuCallback
from menus.layout import Menus
from menus.response import CallbackResponse
from middlewares.user_context import UserContext
from services.data_export import export_database, export_users
from services.registration_alerts import RegistrationAlerts

logger = logging.getLogger(__name__)
ADMIN_ONLY = {"admin": True}
DATA_ENTRIES = (
    ("export_database", Action.EXPORT_DATABASE),
    ("export_csv", Action.EXPORT_CSV),
    ("export_xlsx", Action.EXPORT_XLSX),
)
MAX_UPLOAD_BYTES = 50_000_000


def admin_callback(router: Router, handler, *actions: Action) -> None:
    router.callback_query.register(
        handler, MenuCallback.filter(F.action.in_(set(actions))), flags=ADMIN_ONLY.copy()
    )


async def ping(
    callback: CallbackQuery, menus: Menus, context: UserContext, response: CallbackResponse
) -> None:
    started = perf_counter()
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection("api.telegram.org", 443), 2)
    except (TimeoutError, OSError):
        text = menus.i18n.get("ping_failed", context.language)
    else:
        milliseconds = round((perf_counter() - started) * 1000)
        writer.close()
        text = menus.i18n.get("ping_result", context.language, milliseconds=milliseconds)
    await response.answer(text, alert=True)


async def reload_languages(
    callback: CallbackQuery, menus: Menus, context: UserContext, response: CallbackResponse
) -> None:
    i18n = menus.i18n
    try:
        await i18n.reload()
    except ValueError as exc:
        logger.warning("Language reload rejected: %s", exc)
        text = i18n.get("reload_failed", context.language)
    else:
        text = i18n.get("reload_ok", context.language, count=len(i18n.languages()))
    await response.answer(text, alert=True)


def registration_alert_entry(enabled: bool) -> tuple[str, Action]:
    return ("alerts_turn_off", Action.ALERT_OFF) if enabled else ("alerts_turn_on", Action.ALERT_ON)


async def registration_preference(
    callback: CallbackQuery,
    callback_data: MenuCallback,
    registration_alerts: RegistrationAlerts,
    menus: Menus,
    context: UserContext,
    response: CallbackResponse,
) -> None:
    language = context.language
    message = callback.message
    markup = message.reply_markup if isinstance(message, Message) else None
    if markup is None or not any(
        button.callback_data == callback.data for row in markup.inline_keyboard for button in row
    ):
        await response.answer(menus.i18n.get("button_expired", language), alert=True)
        return

    enabled = callback_data.action == Action.ALERT_ON
    replacement = menus.button(language, *registration_alert_entry(enabled))
    keyboard = [
        [replacement if button.callback_data == callback.data else button for button in row]
        for row in markup.inline_keyboard
    ]
    await registration_alerts.set_enabled(callback.from_user.id, enabled)
    await response.answer()
    try:
        await message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
    except TelegramBadRequest as exc:
        if "message is not modified" not in exc.message.lower():
            raise


async def data_controls(
    callback: CallbackQuery, menus: Menus, context: UserContext, response: CallbackResponse
) -> None:
    language = context.language
    await response.edit(
        menus.i18n.markdown("data_controls_title", language),
        menus.page(language, *DATA_ENTRIES, parent=Action.ADMIN),
    )


async def send_export(
    callback: CallbackQuery,
    callback_data: MenuCallback,
    database: Database,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse,
) -> None:
    i18n = menus.i18n
    language = context.language
    await response.answer(i18n.get("export_preparing", language))
    try:
        with TemporaryDirectory(prefix="telegram-export-") as temporary:
            folder = Path(temporary)
            action = callback_data.action
            path = (
                await export_database(database, folder)
                if action == Action.EXPORT_DATABASE
                else await export_users(database, folder, xlsx=action == Action.EXPORT_XLSX)
            )
            if path.stat().st_size > MAX_UPLOAD_BYTES:
                await callback.bot.send_message(
                    callback.from_user.id, i18n.get("export_too_large", language)
                )
                return
            await callback.bot.send_document(
                callback.from_user.id, FSInputFile(path), protect_content=True
            )
    except (OSError, RuntimeError, ValueError, TelegramAPIError) as exc:
        logger.warning("Admin export failed", extra={"fields": {"error_type": type(exc).__name__}})
        await callback.bot.send_message(callback.from_user.id, i18n.get("export_failed", language))


def register_tools(router: Router) -> None:
    admin_callback(router, ping, Action.PING)
    admin_callback(router, reload_languages, Action.RELOAD_LANGUAGES)
    admin_callback(router, registration_preference, Action.ALERT_ON, Action.ALERT_OFF)
    admin_callback(router, data_controls, Action.DATA_CONTROLS)
    admin_callback(router, send_export, *(action for _, action in DATA_ENTRIES))
