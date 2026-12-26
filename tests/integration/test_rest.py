import pytest

from app.core.exceptions import ServiceError
from app.database.protocols import Record

BASE = "/api/v1/collections/products/documents"


async def test_endpoints(client, reader):
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/ready")).json() == {"status": "ready"}
    reader.ready.assert_awaited_once()
    assert (await client.get("/docs")).status_code == 200
    assert (await client.get("/redoc")).status_code == 200
    assert (await client.get("/openapi.json")).status_code == 200
    collections = (await client.get("/api/v1/collections")).json()["collections"]
    assert [item["name"] for item in collections] == ["orders", "products"]
    schema = (await client.get("/api/v1/collections/products/schema")).json()
    assert schema["supported_filters"]["active"] == ["==", "in"]
    result = await client.get(BASE + "/p1")
    assert result.headers["x-request-id"]
    assert result.json() == {"id": "p1", "fields": {"name": "Tea", "price": 3}}
    assert "password" not in reader.get.await_args.args[0].fields
    reader.get.return_value = None
    assert (await client.get(BASE + "/p1")).status_code == 404


async def test_paging(client, reader):
    r = await client.get(BASE, params={"limit": 1, "order_by": "price"})
    token = r.json()["next_cursor"]
    assert "private_marker" not in r.text
    reader.page.return_value = []
    second = await client.get(BASE, params={"limit": 1, "order_by": "price", "cursor": token})
    assert second.json() == {"documents": [], "next_cursor": None}
    assert reader.page.await_args.args[2].value == 3
    for change in ({"cursor": token + "x"}, {"direction": "desc"}, {"limit": 2}):
        response = await client.get(BASE, params={"limit": 1, "order_by": "price", "cursor": token} | change)
        assert response.status_code == 400
    assert reader.page.await_count == 2


async def test_query_and_aggregate(client, reader):
    query = {"collection": "products", "filters": [{"field": "price", "op": ">", "value": 1}]}
    response = await client.post("/api/v1/query", json=query)
    assert response.json()["documents"][0]["fields"]["price"] == 3
    read, limit, cursor = reader.page.await_args.args
    assert (read.order_by, limit, cursor) == ("price", 20, None)
    for op in ("count", "average", "sum"):
        args = {"operation": op} if op == "count" else {"operation": op, "field": "price"}
        response = await client.post("/api/v1/aggregate", json=query | args)
        assert response.json()["value"] == 3
    reader.aggregate.return_value = None
    assert (await client.post("/api/v1/aggregate", json=query | {"field": "price", "operation": "average"})).json()["value"] is None
    reader.aggregate.return_value = float("nan")
    assert (await client.post("/api/v1/aggregate", json=query | {"operation": "count"})).status_code == 502


@pytest.mark.parametrize(("error", "status"), [
    (ServiceError(504, "database_timeout"), 504), (ServiceError(503, "database_unavailable"), 503),
    (RuntimeError("private_marker"), 500),
])
async def test_sanitized_errors(client, reader, error, status):
    reader.get.side_effect = error
    r = await client.get(BASE + "/p1")
    assert r.status_code == status and "private_marker" not in r.text
    assert r.headers["x-request-id"] == r.json()["request_id"]


async def test_reject_invalid_output(client, reader):
    reader.get.return_value = Record("wrong", {})
    assert (await client.get(BASE + "/p1")).status_code == 502
    reader.page.return_value = [Record("a", {}), Record("b", {})]
    assert (await client.get(BASE + "?limit=1")).status_code == 502
    reader.page.return_value = [Record("a", {})]
    assert (await client.get(BASE + "?limit=1&order_by=price")).status_code == 502
