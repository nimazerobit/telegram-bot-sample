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
SEND_INTERVAL = 1 / 25
WORKER_COUNT = 6
BATCH_SIZE = 250


class BroadcastRateLimiter:
    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.lock = asyncio.Lock()
        self.next_send = 0.0

    async def acquire(self) -> None:
        async with self.lock:
            # A RetryAfter can extend the deadline while this task sleeps.
            while (delay := self.next_send - self.loop.time()) > 0:  # noqa: ASYNC110
                await asyncio.sleep(delay)
            self.next_send = self.loop.time() + SEND_INTERVAL

    def pause(self, seconds: float) -> None:
        self.next_send = max(self.next_send, self.loop.time() + seconds)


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
    async def _copy(source: Message, user_id: int, limiter: BroadcastRateLimiter) -> bool:
        for _ in range(3):
            await limiter.acquire()
            try:
                await source.copy_to(user_id)
            except TelegramRetryAfter as exc:
                limiter.pause(exc.retry_after)
            except TelegramAPIError:
                return False
            else:
                return True
        return False

    async def _run(
        self, command: Message, source: Message, ids: tuple[int, ...], language: str
    ) -> None:
        sent = failed = 0
        limiter = BroadcastRateLimiter()
        pending: asyncio.Queue[int | None] = asyncio.Queue(maxsize=2 * WORKER_COUNT)

        async def send() -> None:
            nonlocal sent, failed
            while (user_id := await pending.get()) is not None:
                if await self._copy(source, user_id, limiter):
                    sent += 1
                else:
                    failed += 1

        try:
            # A failed acknowledgement must not start deliveries.
            await command.answer(self.i18n.get("broadcast_started", language))
            async with asyncio.TaskGroup() as workers:
                for _ in range(WORKER_COUNT):
                    workers.create_task(send())
                async for user_id in self._recipients(ids):
                    await pending.put(user_id)
                for _ in range(WORKER_COUNT):
                    await pending.put(None)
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
