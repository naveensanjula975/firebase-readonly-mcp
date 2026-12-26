import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from google.api_core import exceptions as gcp

from app.core.exceptions import ServiceError
from app.database.protocols import Read
from app.repositories.firestore_repository import FirestoreRepository


async def test_bounded_retry(settings):
    repo = FirestoreRepository(MagicMock(), settings)
    rpc = AsyncMock(side_effect=[gcp.ServiceUnavailable("retry"), 42])
    assert await repo._run(rpc) == 42
    assert rpc.await_count == 2
    repo.timeout = 0.01
    with pytest.raises(ServiceError, match="database_timeout"):
        await repo._run(lambda: asyncio.sleep(1))


@pytest.mark.parametrize(("exception", "status"), [
    (gcp.ServiceUnavailable, 503), (gcp.FailedPrecondition, 422),
    (gcp.InvalidArgument, 422), (gcp.DeadlineExceeded, 504), (gcp.PermissionDenied, 503),
])
async def test_database_errors(settings, exception, status):
    repo = FirestoreRepository(MagicMock(), settings)
    with pytest.raises(ServiceError) as error:
        await repo._run(AsyncMock(side_effect=exception("sensitive detail")))
    assert error.value.status == status
    assert "sensitive" not in str(error.value)


async def test_native_cap(settings, monkeypatch):
    repo = FirestoreRepository(MagicMock(), settings)
    query = MagicMock()
    monkeypatch.setattr(repo, "_query", lambda read: query)
    aggregate = MagicMock()
    monkeypatch.setattr(
        "app.repositories.firestore_repository.AsyncAggregationQuery", aggregate
    )
    aggregate.return_value.get = AsyncMock(
        return_value=[[MagicMock(alias="matched", value=101)]]
    )
    with pytest.raises(ServiceError, match="aggregation_limit_exceeded"):
        await repo.aggregate(Read("products", ("price",)), "count", None, 100)
    query.limit.assert_called_once_with(101)
    aggregate.assert_called_once_with(query.limit.return_value)
    aggregate.return_value.count.assert_called_once_with(alias="matched")


async def test_empty_average(settings, monkeypatch):
    repo = FirestoreRepository(MagicMock(), settings)
    query = MagicMock()
    monkeypatch.setattr(repo, "_query", lambda read: query)
    aggregate = MagicMock()
    monkeypatch.setattr(
        "app.repositories.firestore_repository.AsyncAggregationQuery", aggregate
    )
    aggregate.return_value.get = AsyncMock(
        return_value=[[MagicMock(alias="matched", value=0.0), MagicMock(alias="metric", value=0)]]
    )
    result = await repo.aggregate(Read("products", ("price",)), "average", "price", 10)
    assert result is None
    aggregate.return_value.count.assert_called_once_with(alias="matched")
    aggregate.return_value.avg.assert_called_once_with("price", alias="metric")
