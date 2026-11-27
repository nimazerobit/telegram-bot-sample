"""Console and optional rotating, redacted application logs."""

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from urllib.parse import quote

from sqlalchemy.engine import make_url

from config.settings import Settings

update_id: ContextVar[int | None] = ContextVar("update_id", default=None)
TOKEN_PATTERN = re.compile(r"\b\d{5,15}:[A-Za-z0-9_-]{20,}\b")


class BotLogFormatter(logging.Formatter):
    def __init__(self, log_format: str, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self.log_format = log_format
        self.secrets = tuple(secret for secret in secrets if secret)

    def redact(self, text: str) -> str:
        for secret in self.secrets:
            text = text.replace(secret, "[redacted]")
        return TOKEN_PATTERN.sub("[redacted]", text)

    def _safe_value(self, value: object) -> object:
        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, dict):
            return {self.redact(str(key)): self._safe_value(item) for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [self._safe_value(item) for item in value]
        return self.redact(str(value))

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds")
        data = {
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": self.redact(record.getMessage()),
        }
        fields = dict(getattr(record, "fields", {}))
        if (current_update := update_id.get()) is not None:
            fields["update_id"] = current_update
        if fields:
            data["fields"] = self._safe_value(fields)
        if record.exc_info:
            data["exception"] = self.redact(self.formatException(record.exc_info))
        if self.log_format == "json":
            return json.dumps(data, ensure_ascii=False)
        line = f"{timestamp} {record.levelname:<8} {record.name} {data['message']}"
        if fields:
            line += " " + json.dumps(data["fields"], ensure_ascii=False)
        if "exception" in data:
            line += "\n" + data["exception"]
        return line


def configure_logging(settings: Settings) -> None:
    password = make_url(settings.database_url).password or ""
    formatter = BotLogFormatter(
        settings.log_format,
        (settings.bot_token, password, quote(password, safe="")),
    )
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if settings.log_file:
        settings.log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                settings.log_file, maxBytes=5_000_000, backupCount=3, encoding="utf-8"
            )
        )
    for handler in handlers:
        handler.setFormatter(formatter)
    logging.basicConfig(level=settings.log_level, handlers=handlers, force=True)
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    # HTTP client debug traces can include request URLs and bodies.
    for name in ("aiohttp", "asyncpg", "aiosqlite", "sqlalchemy.engine", "sqlalchemy.pool"):
        logging.getLogger(name).setLevel(logging.WARNING)
