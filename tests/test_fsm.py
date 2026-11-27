import asyncio

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey

from middlewares.fsm import ActiveEventIsolation, SparseMemoryStorage


async def test_idle_chats_leave_no_state_or_locks():
    isolation = ActiveEventIsolation()
    storage = SparseMemoryStorage()
    for user_id in range(100):
        key = StorageKey(bot_id=1, chat_id=user_id, user_id=user_id)
        async with isolation.lock(key):
            state = FSMContext(storage, key)
            assert await state.get_state() is None
            await state.set_state("draft")
            await state.set_data({"draft": "hello"})
            assert await state.get_data() == {"draft": "hello"}
            await state.clear()
    assert not storage.storage
    assert not isolation._locks


async def test_concurrent_updates_for_one_chat_stay_serialized():
    isolation = ActiveEventIsolation()
    key = StorageKey(bot_id=1, chat_id=2, user_id=2)
    active = 0

    async def update():
        nonlocal active
        async with isolation.lock(key):
            active += 1
            await asyncio.sleep(0)
            assert active == 1
            active -= 1

    await asyncio.gather(*(update() for _ in range(50)))
    assert not isolation._locks
