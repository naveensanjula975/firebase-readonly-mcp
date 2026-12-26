import os

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.core.config import Settings
from app.main import create_app
from scripts.seed_emulator import check_target

pytestmark = [
    pytest.mark.emulator,
    pytest.mark.skipif(os.getenv("RUN_EMULATOR_TESTS") != "1", reason="use make test-integration"),
]


@pytest.fixture
async def live_emulator():
    check_target()
    settings = Settings(
        _env_file=None, app_env="development", firestore_auth_mode="emulator",
        firebase_project_id="demo-firebase-mcp", firestore_database_id="(default)",
        firestore_emulator_host="127.0.0.1:8080", auth_mode="bearer",
        mcp_api_key="test" * 10, cursor_signing_key="cursor" * 8, redis_enabled=False,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
        headers={"Authorization": f"Bearer {settings.mcp_api_key.get_secret_value()}"},
    ) as http:
        yield http


async def test_emulator_reads(live_emulator):
    client = live_emulator
    assert (await client.get("/ready")).status_code == 200
    url = "/api/v1/collections/products/documents"
    doc = await client.get(url + "/p1")
    assert doc.json()["fields"]["name"] == "Tea" and "private_note" not in doc.text
    assert (await client.get(url + "/missing")).status_code == 404
    args = {"order_by": "price", "limit": 2}
    page = (await client.get(url, params=args)).json()
    assert [r["id"] for r in page["documents"]] == ["p1", "p2"]
    more = (await client.get(url, params=args | {"cursor": page["next_cursor"]})).json()
    assert [r["id"] for r in more["documents"]] == ["p3"] and more["next_cursor"] is None
    for field, op, value, expected in [
        ("price", "==", 99, []), ("price", ">=", 9, ["p3"]),
        ("active", "==", True, ["p1", "p3"]), ("price", "in", [5], ["p1", "p2"]),
        ("tags", "array-contains", "hot", ["p1", "p2", "p3"]),
        ("created_at", "<", "2026-01-02T00:00:00Z", ["p1"]),
    ]:
        result = await client.post("/api/v1/query", json={
            "collection": "products", "filters": [{"field": field, "op": op, "value": value}],
        })
        assert [r["id"] for r in result.json()["documents"]] == expected


async def test_emulator_native_aggregates(live_emulator):
    for op, value in (("count", 2), ("sum", 30), ("average", 15)):
        query = {
            "collection": "orders", "operation": op,
            "filters": [{"field": "status", "op": "==", "value": "completed"}],
        }
        if op != "count":
            query["field"] = "total"
        result = await live_emulator.post("/api/v1/aggregate", json=query)
        assert result.json()["value"] == value


async def test_mcp_emulator(live_emulator):
    async with streamable_http_client(
        "http://127.0.0.1/mcp", http_client=live_emulator
    ) as (read, write, _), ClientSession(read, write) as session:
        await session.initialize()
        result = await session.call_tool("get_document", {"collection": "products", "document_id": "p2"})
        assert result.structuredContent["fields"]["name"] == "Coffee"
        assert "never_return_this" not in result.model_dump_json()
