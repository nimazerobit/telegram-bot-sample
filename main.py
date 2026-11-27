import asyncio
import logging

from aiogram import Bot, Dispatcher

from config.logging import configure_logging
from config.settings import Settings
from database.db import Database
from database.migrate import require_current_schema
from database.repositories.feedback_repository import FeedbackRepository
from database.repositories.user_repository import UserRepository
from handlers import setup_routers
from menus.layout import Menus
from menus.response import CallbackMiddleware
from middlewares.fsm import ActiveEventIsolation, SparseMemoryStorage
from middlewares.observability import PollingReadinessMiddleware, UpdateLoggingMiddleware
from middlewares.user_context import UserContextMiddleware
from services.broadcast import Broadcast
from services.commands import configure_commands
from services.i18n import I18nService
from services.registration_alerts import RegistrationAlerts
from services.user_service import UserService

logger = logging.getLogger(__name__)


def build_dispatcher(settings: Settings, database: Database, i18n: I18nService) -> Dispatcher:
    dialect = database.engine.dialect.name
    users = UserService(
        UserRepository(database.sessions, dialect), settings.activity_interval_seconds
    )
    broadcast = Broadcast(database, i18n)
    dispatcher = Dispatcher(
        storage=SparseMemoryStorage(),
        events_isolation=ActiveEventIsolation(),
        settings=settings,
        users=users,
        database=database,
        broadcast=broadcast,
        registration_alerts=RegistrationAlerts(database, settings.admin_ids),
        i18n=i18n,
        menus=Menus(i18n),
        feedback=FeedbackRepository(database.sessions, dialect),
    )
    dispatcher.shutdown.register(broadcast.close)
    dispatcher.update.outer_middleware(UpdateLoggingMiddleware(i18n, settings.slow_update_ms))
    dispatcher.callback_query.outer_middleware(CallbackMiddleware())
    dispatcher.include_router(setup_routers(UserContextMiddleware(users, i18n, settings.admin_ids)))
    return dispatcher


async def main(settings: Settings) -> None:
    i18n = I18nService(settings.lang_dir, "en", settings.timezone)
    database = Database(settings)
    logger.info(
        "Starting bot",
        extra={"fields": {"database": database.engine.dialect.name, "locales": i18n.languages()}},
    )
    try:
        await database.prepare()
        await require_current_schema(database)
        dispatcher = build_dispatcher(settings, database, i18n)
        async with Bot(settings.bot_token).context() as bot:
            bot.session.middleware(PollingReadinessMiddleware())
            identity = await bot.me()
            webhook = await bot.get_webhook_info()
            if webhook.url:
                raise RuntimeError("A webhook is active. Remove it before starting long polling.")
            await configure_commands(bot, i18n, settings.commands)
            logger.info(
                "Bot ready",
                extra={"fields": {"bot_id": identity.id, "username": identity.username}},
            )
            await dispatcher.start_polling(
                bot,
                allowed_updates=dispatcher.resolve_used_update_types(),
                tasks_concurrency_limit=settings.max_concurrent_updates,
                tasks_shutdown_timeout=10,
                close_bot_session=False,
            )
    finally:
        await database.close()


def run() -> None:
    try:
        settings = Settings.from_env()
    except (ValueError, KeyError) as exc:
        raise SystemExit(f"Configuration error: {exc}") from None

    configure_logging(settings)
    try:
        asyncio.run(main(settings))
    except KeyboardInterrupt:
        logger.info("Bot stopped")
    except Exception:
        logger.exception("Bot stopped after an error")
        raise SystemExit(1) from None


if __name__ == "__main__":
    run()
