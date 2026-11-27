from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from config.settings import MAX_TELEGRAM_ID
from handlers.admin_tools import ADMIN_ONLY
from middlewares.user_context import UserContext
from services.broadcast import Broadcast
from services.i18n import I18nService

MAX_TARGET_IDS = 500


def recipient_ids(args: str | None) -> tuple[int, ...]:
    if not args:
        return ()
    parts = [part.strip() for part in args.split(",")]
    if len(parts) > MAX_TARGET_IDS or any(
        not part.isascii()
        or not part.isdecimal()
        or len(part) > 16
        or not 1 <= int(part) <= MAX_TELEGRAM_ID
        for part in parts
    ):
        raise ValueError("Expected a comma-separated list of Telegram user IDs")
    return tuple(dict.fromkeys(map(int, parts)))


async def broadcast_handler(
    message: Message,
    command: CommandObject,
    broadcast: Broadcast,
    context: UserContext,
    i18n: I18nService,
) -> None:
    language = context.language
    source = message.reply_to_message
    if source is None or source.has_protected_content:
        await message.answer(i18n.get("broadcast_usage", language))
        return
    try:
        ids = recipient_ids(command.args)
    except ValueError:
        await message.answer(i18n.get("broadcast_invalid_ids", language, limit=MAX_TARGET_IDS))
        return
    if not broadcast.start(message, source, ids, language):
        await message.answer(i18n.get("broadcast_busy", language))


def create_router() -> Router:
    router = Router(name="broadcast")
    router.message.register(broadcast_handler, Command("broadcast"), flags=ADMIN_ONLY.copy())
    return router
