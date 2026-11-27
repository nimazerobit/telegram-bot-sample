"""Keep idle chats from accumulating state and event locks."""

from asyncio import Lock
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

from aiogram.fsm.storage.base import BaseEventIsolation, StateType, StorageKey
from aiogram.fsm.storage.memory import MemoryStorage


class ActiveEventIsolation(BaseEventIsolation):
    def __init__(self) -> None:
        self._locks: dict[StorageKey, tuple[Lock, int]] = {}

    @asynccontextmanager
    async def lock(self, key: StorageKey) -> AsyncIterator[None]:
        entry = self._locks.get(key)
        lock, users = entry if entry else (Lock(), 0)
        self._locks[key] = (lock, users + 1)
        try:
            async with lock:
                yield
        finally:
            _, users = self._locks[key]
            if users == 1:
                del self._locks[key]
            else:
                self._locks[key] = (lock, users - 1)

    async def close(self) -> None:
        # In-flight locks are removed by their context managers.
        pass


class SparseMemoryStorage(MemoryStorage):
    async def get_state(self, key: StorageKey) -> str | None:
        record = self.storage.get(key)
        return record.state if record else None

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        record = self.storage.get(key)
        return record.data.copy() if record else {}

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        if state is not None or key in self.storage:
            await super().set_state(key, state)
            self._prune(key)

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        if data or key in self.storage:
            await super().set_data(key, data)
            self._prune(key)

    def _prune(self, key: StorageKey) -> None:
        record = self.storage[key]
        if record.state is None and not record.data:
            del self.storage[key]
