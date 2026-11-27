"""Run one paced broadcast at a time without blocking the update handler."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import suppress

from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import Message
from sqlalchemy import select

from database.db import Database
from database.models import User
from services.i18n import I18nService

logger = logging.getLogger(__name__)
SEND_INTERVAL = 0.06
BATCH_SIZE = 250


class Broadcast:
    def __init__(self, database: Database, i18n: I18nService) -> None:
        self.database = database
        self.i18n = i18n
        self.task: asyncio.Task[None] | None = None

    def start(self, command: Message, source: Message, ids: tuple[int, ...], language: str) -> bool:
        if self.task is not None and not self.task.done():
            return False
        self.task = asyncio.create_task(self._run(command, source, ids, language), name="broadcast")
        return True

    async def close(self) -> None:
        if self.task is not None:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task

    async def _recipients(self, ids: tuple[int, ...]) -> AsyncIterator[int]:
        cursor = 0
        while True:
            query = (
                select(User.telegram_id)
                .where(User.is_blocked.is_(False), User.telegram_id > cursor)
                .order_by(User.telegram_id)
                .limit(BATCH_SIZE)
            )
            if ids:
                query = query.where(User.telegram_id.in_(ids))
            async with self.database.sessions() as session:
                batch = (await session.scalars(query)).all()
            for user_id in batch:
                yield user_id
            if len(batch) < BATCH_SIZE:
                return
            cursor = batch[-1]

    @staticmethod
    async def _copy(source: Message, user_id: int) -> bool:
        for _ in range(3):
            try:
                await source.copy_to(user_id)
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after)
            except TelegramAPIError:
                return False
            else:
                return True
        return False

    async def _run(
        self, command: Message, source: Message, ids: tuple[int, ...], language: str
    ) -> None:
        sent = failed = 0
        try:
            # A failed acknowledgement must not start deliveries.
            await command.answer(self.i18n.get("broadcast_started", language))
            async for user_id in self._recipients(ids):
                if await self._copy(source, user_id):
                    sent += 1
                else:
                    failed += 1
                await asyncio.sleep(SEND_INTERVAL)
            key = "broadcast_done"
        except Exception:
            logger.exception("Broadcast stopped unexpectedly")
            key = "broadcast_interrupted"
        skipped = len(ids) - sent - failed if ids else 0
        logger.info(
            "Broadcast finished",
            extra={
                "fields": {
                    "sent": sent,
                    "failed": failed,
                    "skipped": skipped,
                }
            },
        )
        try:
            await command.answer(
                self.i18n.get(key, language, sent=sent, failed=failed, skipped=skipped)
            )
        except TelegramAPIError:
            logger.warning("Could not deliver broadcast report")
