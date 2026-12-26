import asyncio
import os
import secrets

import pytest
from redis.asyncio import Redis

from app.core.exceptions import ServiceError
from app.core.rate_limiter import RedisLimiter

pytestmark = [
    pytest.mark.redis,
    pytest.mark.skipif("TEST_REDIS_PORT" not in os.environ, reason="use make test-redis"),
]


async def test_atomic_limit_across_replicas():
    port = int(os.environ["TEST_REDIS_PORT"])
    project = "demo-" + secrets.token_hex(8)
    async with Redis(host="127.0.0.1", port=port) as first, Redis(
        host="127.0.0.1", port=port
    ) as second:
        replicas = [RedisLimiter(connection, 5, project) for connection in (first, second)]
        results = await asyncio.gather(
            *(replicas[i % 2].check("same") for i in range(20)), return_exceptions=True
        )
        assert results.count(None) == 5
        assert sum(isinstance(e, ServiceError) and e.status == 429 for e in results) == 15
        assert 0 < await first.ttl(f"firestore:{project}:same") <= 60
        await replicas[1].check("other")
