"""Typed application settings. Importing this module performs no I/O."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_TELEGRAM_ID = (1 << 52) - 1
DEFAULT_COMMANDS = ("start", "help", "profile", "settings", "language", "cancel")
SUPPORTED_COMMANDS = frozenset((*DEFAULT_COMMANDS, "admin", "broadcast"))
DEFAULT_DATABASE_URL = "sqlite+aiosqlite:///bot.db"


def _project_path(value: str) -> Path:
    return (PROJECT_ROOT / value).resolve()


def _database_url(value: str) -> str:
    try:
        url = make_url(value)
    except ArgumentError:
        raise ValueError("DATABASE_URL is not a valid SQLAlchemy URL") from None
    if url.drivername == "sqlite+aiosqlite" and url.database:
        if url.database != ":memory:":
            url = url.set(database=_project_path(url.database).as_posix())
    elif url.drivername != "postgresql+asyncpg":
        raise ValueError("DATABASE_URL must use sqlite+aiosqlite or postgresql+asyncpg")
    return url.render_as_string(hide_password=False)


def _positive_int(value: str, name: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise ValueError(f"{name} must be a positive integer") from None
    if number < 1:
        raise ValueError(f"{name} must be a positive integer")
    return number


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = field(repr=False)
    database_url: str = field(repr=False)
    lang_dir: Path = PROJECT_ROOT / "lang"
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("UTC"))
    admin_ids: frozenset[int] = frozenset()
    commands: tuple[str, ...] = DEFAULT_COMMANDS
    log_level: str = "INFO"
    log_format: str = "text"
    log_file: Path | None = None
    max_concurrent_updates: int = 32
    slow_update_ms: int = 1000
    activity_interval_seconds: int = 300

    @classmethod
    def from_env(cls, *, require_token: bool = True) -> "Settings":
        values = {**dotenv_values(PROJECT_ROOT / ".env"), **os.environ}

        def get(name: str, default: str = "") -> str:
            return (values.get(name) or default).strip()

        token = get("BOT_TOKEN")
        if require_token and not token:
            raise ValueError("BOT_TOKEN is required")
        admin_ids = frozenset(
            _positive_int(part, "ADMIN_IDS") for part in get("ADMIN_IDS").split(",") if part.strip()
        )
        if any(user_id > MAX_TELEGRAM_ID for user_id in admin_ids):
            raise ValueError("ADMIN_IDS must contain valid Telegram user IDs")
        log_level = get("LOG_LEVEL", "INFO").upper()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL")
        log_format = get("LOG_FORMAT", "text").lower()
        if log_format not in {"text", "json"}:
            raise ValueError("LOG_FORMAT must be text or json")
        log_file = get("LOG_FILE")
        raw_commands = values.get("BOT_COMMANDS")
        commands = (
            DEFAULT_COMMANDS
            if raw_commands is None
            else tuple(
                dict.fromkeys(
                    part.strip().removeprefix("/")
                    for part in raw_commands.split(",")
                    if part.strip()
                )
            )
        )
        if unknown := set(commands) - SUPPORTED_COMMANDS:
            raise ValueError(f"Unknown BOT_COMMANDS entries: {', '.join(sorted(unknown))}")
        return cls(
            bot_token=token,
            database_url=_database_url(get("DATABASE_URL", DEFAULT_DATABASE_URL)),
            lang_dir=_project_path(get("LANG_DIR", "lang")),
            timezone=ZoneInfo(get("TIMEZONE", "UTC")),
            admin_ids=admin_ids,
            commands=commands,
            log_level=log_level,
            log_format=log_format,
            log_file=_project_path(log_file) if log_file else None,
            max_concurrent_updates=_positive_int(
                get("MAX_CONCURRENT_UPDATES", "32"), "MAX_CONCURRENT_UPDATES"
            ),
            slow_update_ms=_positive_int(get("SLOW_UPDATE_MS", "1000"), "SLOW_UPDATE_MS"),
            activity_interval_seconds=_positive_int(
                get("ACTIVITY_INTERVAL_SECONDS", "300"), "ACTIVITY_INTERVAL_SECONDS"
            ),
        )
