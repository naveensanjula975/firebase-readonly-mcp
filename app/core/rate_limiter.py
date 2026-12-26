from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable
from typing import TYPE_CHECKING, Protocol, cast

from app.core.exceptions import ServiceError

if TYPE_CHECKING:
    from redis.asyncio import Redis


class Limiter(Protocol):
    async def check(self, client: str) -> None: ...


def _enforce(count: int, maximum: int) -> None:
    if count > maximum:
        raise ServiceError(429, "rate_limited")


class LocalLimiter:
    """Fixed windows. No yield between checking and incrementing in one event loop."""

    def __init__(self, maximum: int) -> None:
        self.maximum = maximum
        self.window = -1
        self.counts: dict[str, int] = {}

    async def check(self, client: str) -> None:
        now = int(time.monotonic() // 60)
        if self.window != now:
            self.counts.clear()
            self.window = now
        self.counts[client] = self.counts.get(client, 0) + 1
        _enforce(self.counts[client], self.maximum)


INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], 60) end
return count
"""


class RedisLimiter:
    def __init__(self, redis: Redis, maximum: int, project: str) -> None:
        self.redis = redis
        self.maximum = maximum
        self.project = project

    async def check(self, client: str) -> None:
        from redis.exceptions import RedisError

        try:
            async with asyncio.timeout(3):
                # Redis shares command annotations between sync and async clients.
                result = self.redis.eval(INCREMENT, 1, f"firestore:{self.project}:{client}")
                count = await cast(Awaitable[int], result)
        except (TimeoutError, RedisError):
            raise ServiceError(503, "rate_limiter_unavailable") from None
        _enforce(int(count), self.maximum)
