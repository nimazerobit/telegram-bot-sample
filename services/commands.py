import re

from aiogram import Bot
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats

from config.settings import DEFAULT_COMMANDS as COMMANDS
from services.i18n import I18nService


async def configure_commands(
    bot: Bot, i18n: I18nService, names: tuple[str, ...] = COMMANDS
) -> None:
    scope = BotCommandScopeAllPrivateChats()
    codes = (("", i18n.default_language),) + tuple(
        (code, code) for code in i18n.languages() if re.fullmatch(r"[a-z]{2}", code)
    )
    for code, locale in codes:
        commands = [
            BotCommand(command=name, description=i18n.get(f"command_{name}", locale))
            for name in names
        ]
        await bot.set_my_commands(commands, scope=scope, language_code=code or None)
