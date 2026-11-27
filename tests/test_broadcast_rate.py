import asyncio

from services.broadcast import SEND_INTERVAL, BroadcastRateLimiter


async def test_waiting_senders_respect_shared_flood_control():
    limiter = BroadcastRateLimiter()
    await limiter.acquire()
    first = asyncio.create_task(limiter.acquire())
    second = asyncio.create_task(limiter.acquire())
    await asyncio.sleep(0)
    limiter.pause(SEND_INTERVAL * 2)
    deadline = limiter.next_send

    await first
    assert limiter.loop.time() >= deadline
    assert limiter.next_send >= deadline + SEND_INTERVAL
    await second
