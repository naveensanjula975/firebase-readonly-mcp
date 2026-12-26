from unittest.mock import AsyncMock

import httpx
import pytest
from redis.exceptions import ConnectionError

from app.core.exceptions import ServiceError
from app.core.rate_limiter import LocalLimiter, RedisLimiter
from app.database.protocols import Record
from app.main import create_app


@pytest.mark.parametrize("path", [
    "/ready", "/api/v1/collections", "/mcp", "/mcp/", "/mcp/mcp", "/%6dcp",
])
async def test_no_auth_bypass(client, path):
    client.headers.clear()
    assert (await client.get(path)).status_code == 401
    assert (await client.post(path, json={})).status_code == 401
    denied = await client.post(path, json={}, headers={"Authorization": "Bearer invalid"})
    assert denied.status_code == 401 and denied.headers["www-authenticate"] == "Bearer"


async def test_transport_constraints(client):
    assert (await client.get("/health", headers={"Host": "malicious.example"})).status_code == 400
    assert (await client.post("/mcp", json={}, headers={"Origin": "null"})).status_code == 403
    assert (await client.post("/mcp", content="hello")).status_code == 415
    assert (await client.post("/mcp", json={"data": "x" * 40000})).status_code == 413
    assert (await client.post("/mcp/mcp", json={})).status_code == 404
    assert (await client.get("/mcp")).status_code == 405
    assert (await client.get("/ready", headers=[("Authorization", "a"), ("Authorization", "b")])).status_code == 400


async def test_response_size(settings, reader, headers):
    app = create_app(settings.model_copy(update={"max_response_bytes": 4096}), reader)
    reader.page.return_value = [Record("a", {"tags": ["x" * 200] * 32})]
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost", headers=headers
    ) as client:
        response = await client.get("/api/v1/collections/products/documents")
        assert response.status_code == 502
        assert response.json()["error"] == "response_too_large"


async def test_policy_denials(client, reader):
    base = "/api/v1/collections/products/documents"
    for path in ("/api/v1/collections/private/schema", "/api/v1/collections/private/documents"):
        assert (await client.get(path)).status_code == 403
    for suffix in ("/__bad__", "/%2E%2E", "/p1%2Forders", "/*", "?limit=51", "?offset=2"):
        assert (await client.get(base + suffix)).status_code in {404, 422}
    assert (await client.get(base + "?order_by=password")).status_code == 403
    for args, status in [
        ({"collection": "private"}, 403), ({"collection": "users/sub"}, 422),
        ({"order_by": "category"}, 403), ({"limit": True}, 422), ({"limit": 51}, 422),
        ({"filters": [{"field": "password", "op": "==", "value": "hidden"}]}, 403),
        ({"filters": [{"field": "active", "op": "==", "value": 1}]}, 422),
        ({"filters": [{"field": "price", "op": "in", "value": list(range(11))}]}, 422),
        ({"filters": [{"field": "price", "op": "==", "value": 1}] * 5}, 422),
        ({"filters": [{"field": "name", "op": "==", "value": "hi"}]}, 403),
    ]:
        result = await client.post("/api/v1/query", json={"collection": "products"} | args)
        assert result.status_code == status
    for op, field, status in (("count", "price", 422), ("sum", "category", 403), ("sum", None, 403)):
        result = await client.post("/api/v1/aggregate", json={
            "collection": "products", "operation": op, "field": field,
        })
        assert result.status_code == status
    reader.get.assert_not_called()
    reader.page.assert_not_called()
    reader.aggregate.assert_not_called()


async def test_audit(client, headers, capsys, caplog):
    result = await client.post("/api/v1/query", json={
        "collection": "products", "filters": [{"field": "category", "op": "==", "value": "unique_filter"}],
    })
    assert result.status_code == 200
    captured = capsys.readouterr()
    log = captured.out + captured.err + caplog.text
    assert result.headers["x-request-id"] in log
    for hidden in ("unique_filter", "private_marker", headers["Authorization"].split()[1]):
        assert hidden not in log


async def test_shared_limit(app, client):
    app.state.limiter = LocalLimiter(1)
    assert (await client.get("/api/v1/collections")).status_code == 200
    response = await client.post("/mcp", json={})
    assert response.status_code == 429 and response.headers["retry-after"] == "60"
    await app.state.limiter.check("other")


async def test_redis_fail_closed():
    backend = AsyncMock()
    backend.eval.side_effect = [1, 2, ConnectionError("connection")]
    limiter = RedisLimiter(backend, 1, "demo")
    await limiter.check("actor")
    with pytest.raises(ServiceError, match="rate_limited"):
        await limiter.check("actor")
    with pytest.raises(ServiceError, match="rate_limiter_unavailable"):
        await limiter.check("actor")


async def test_declared_size_and_chunked_limit(client, reader):
    response = await client.post(
        "/api/v1/query", content=b"{}", headers={"Content-Type": "application/json", "Content-Length": "3"}
    )
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_content_length"

    async def chunks():
        yield b"x" * 20000
        yield b"x" * 20000

    response = await client.post("/api/v1/query", content=chunks(), headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    reader.page.assert_not_called()


async def test_mcp_failure_audit_excludes_payload(client, capsys, caplog):
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "query_documents", "arguments": {
            "collection": "products",
            "filters": [{"field": "private", "op": "==", "value": "sensitive_marker"}],
        }},
    }
    response = await client.post(
        "/mcp", json=payload, headers={"Accept": "application/json, text/event-stream"}
    )
    assert response.json()["result"]["isError"]
    captured = capsys.readouterr()
    logs = captured.out + captured.err + caplog.text
    assert response.headers["x-request-id"] in logs
    assert "sensitive_marker" not in logs + response.text
