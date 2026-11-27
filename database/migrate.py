"""Run with python -m database.migrate [upgrade|current|revision]."""

import argparse
import asyncio
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Connection

from config.logging import configure_logging
from config.settings import Settings
from database.db import Database

logger = logging.getLogger(__name__)


def migration_config() -> Config:
    config = Config()
    location = Path(__file__).resolve().parent / "migrations"
    config.set_main_option("script_location", location.as_posix().replace("%", "%%"))
    return config


def _upgrade(connection: Connection) -> None:
    config = migration_config()
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


def _heads(connection: Connection) -> tuple[str, ...]:
    return MigrationContext.configure(connection).get_current_heads()


async def upgrade(database: Database) -> None:
    async with database.engine.connect() as connection:
        await connection.run_sync(_upgrade)


async def current(database: Database) -> tuple[str, ...]:
    async with database.engine.connect() as connection:
        return await connection.run_sync(_heads)


async def require_current_schema(database: Database) -> None:
    expected = set(ScriptDirectory.from_config(migration_config()).get_heads())
    if set(await current(database)) != expected:
        raise RuntimeError(
            "Database schema is out of date. Run python -m database.migrate before starting the bot."
        )


async def _run(action: str) -> None:
    settings = Settings.from_env(require_token=False)
    configure_logging(settings)
    database = Database(settings)
    try:
        if action == "upgrade":
            await database.prepare()
            await upgrade(database)
        logger.info("Database revision", extra={"fields": {"revisions": await current(database)}})
    finally:
        await database.close()


def cli() -> None:
    parser = argparse.ArgumentParser(description="Manage the bot database schema")
    parser.add_argument(
        "action", choices=("upgrade", "current", "revision"), default="upgrade", nargs="?"
    )
    parser.add_argument("--message", help="Migration description for the revision action")
    args = parser.parse_args()
    if args.action == "revision":
        if not args.message:
            parser.error("revision requires --message")
        command.revision(migration_config(), message=args.message)
        return
    try:
        asyncio.run(_run(args.action))
    except (RuntimeError, ValueError) as exc:
        parser.exit(1, f"Migration failed: {exc}\n")


if __name__ == "__main__":
    cli()
