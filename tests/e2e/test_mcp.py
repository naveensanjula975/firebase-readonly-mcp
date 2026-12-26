import json
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

CASES = {
    "list_collections": {},
    "describe_collection": {"collection": "products"},
    "get_document": {"collection": "products", "document_id": "p1"},
    "list_documents": {"collection": "products", "limit": 2},
    "query_documents": {"collection": "products", "filters": [{"field": "active", "op": "==", "value": True}]},
    "count_documents": {"collection": "orders"},
    "aggregate_documents": {"collection": "orders", "operation": "average", "field": "total"},
}


async def test_sdk_roundtrip(client):
    async with streamable_http_client(
        "http://127.0.0.1/mcp", http_client=client
    ) as (read, write, _), ClientSession(read, write) as session:
        init = await session.initialize()
        assert init.serverInfo.name == "firebase-readonly"
        tools = (await session.list_tools()).tools
        assert {item.name for item in tools} == set(CASES)
        for item in tools:
            assert item.annotations.readOnlyHint and item.annotations.idempotentHint
            assert item.annotations.destructiveHint is False
            assert item.inputSchema["additionalProperties"] is False
            assert item.outputSchema["type"] == "object"
            result = await session.call_tool(item.name, CASES[item.name])
            assert not result.isError and result.structuredContent
            assert "private_marker" not in result.model_dump_json()
        for args in ({"collection": "private"}, {"collection": "products", "limit": 99},
                     {"collection": "products", "password": "sensitive_marker"}):
            failure = await session.call_tool("list_documents", args)
            assert failure.isError and "sensitive_marker" not in failure.model_dump_json()
            assert json.loads(failure.content[0].text)["request_id"]


async def test_exact_path(client):
    payload = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-11-25", "capabilities": {},
        "clientInfo": {"name": "tests", "version": "1"},
    }}
    response = await client.post("/mcp", json=payload, headers={"Accept": "application/json, text/event-stream"})
    assert response.status_code == 200 and not response.history
    assert response.json()["result"]["protocolVersion"] == "2025-11-25"
    assert (await client.post("/mcp", json=payload, headers={"Accept": "text/plain"})).status_code == 406
    assert (await client.post("/mcp/", json=payload)).status_code == 404


async def test_manager_lifespan(app, headers, monkeypatch):
    events = []
    run = app.state.manager.run

    @asynccontextmanager
    async def observed_run():
        async with run():
            events.append("startup")
            yield
        events.append("shutdown")

    monkeypatch.setattr(app.state.manager, "run", observed_run)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost", headers=headers
    ) as http:
        assert events == ["startup"]
        assert (await http.get("/ready")).status_code == 200
    assert events == ["startup", "shutdown"]
