#!/bin/sh
set -eu

# Random loopback port and disposable database. Never consume a deployment's REDIS_URL.
container=$(docker run --rm -d -p 127.0.0.1::6379 redis:7.4-alpine \
    redis-server --save '' --appendonly no)
trap 'docker stop "$container" >/dev/null' EXIT
for attempt in 1 2 3 4 5 6 7 8 9 10; do
    if docker exec "$container" redis-cli ping 2>/dev/null | grep -qx PONG; then
        port=$(docker port "$container" 6379/tcp | sed -n 's/^127\.0\.0\.1://p')
        test -n "$port"
        TEST_REDIS_PORT="$port" "${UV:-uv}" run --locked python -m pytest tests/integration/test_redis.py
        exit 0
    fi
    sleep 1
done
echo "Local Redis did not become ready" >&2
exit 1
