from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from google.api_core import exceptions as gcp
from google.cloud.firestore_v1 import AsyncClient, AsyncQuery
from google.cloud.firestore_v1.async_aggregation import AsyncAggregationQuery
from google.cloud.firestore_v1.base_query import FieldFilter

from app.core.config import Settings
from app.core.exceptions import ServiceError
from app.database.protocols import Position, Read, Record
from app.policies.field_policy import Operation

T = TypeVar("T")


class FirestoreRepository:
    def __init__(self, client: AsyncClient, settings: Settings) -> None:
        self.client = client
        self.timeout = settings.query_timeout_seconds
        self.slots = asyncio.Semaphore(settings.db_concurrency)

    async def _run(self, call: Callable[[], Awaitable[T]]) -> T:
        # One total budget, including queue time, backoff and at most two RPCs.
        try:
            async with asyncio.timeout(self.timeout):
                async with self.slots:
                    try:
                        return await call()
                    except gcp.ServiceUnavailable:
                        await asyncio.sleep(0.1)
                        return await call()
        except (TimeoutError, gcp.DeadlineExceeded):
            raise ServiceError(504, "database_timeout") from None
        except gcp.FailedPrecondition:
            raise ServiceError(422, "query_requires_index") from None
        except gcp.InvalidArgument:
            raise ServiceError(422, "unsupported_query") from None
        except gcp.GoogleAPICallError:
            raise ServiceError(503, "database_unavailable") from None

    def _query(self, read: Read) -> AsyncQuery:
        query = AsyncQuery(self.client.collection(read.collection))
        for item in read.filters:
            query = query.where(filter=FieldFilter(item.field, item.op, item.value))
        return query

    async def ready(self, collection: str) -> None:
        query = self.client.collection(collection).select([]).limit(1)
        await self._run(lambda: query.get(retry=None, timeout=self.timeout))

    async def get(self, read: Read, document_id: str) -> Record | None:
        ref = self.client.collection(read.collection).document(document_id)
        snap = await self._run(
            lambda: ref.get(field_paths=list(read.fields), retry=None, timeout=self.timeout)
        )
        return Record(snap.id, snap.to_dict() or {}) if snap.exists else None

    async def page(self, read: Read, limit: int, after: Position | None) -> list[Record]:
        query = self._query(read).select(list(read.fields))
        direction = "DESCENDING" if read.descending else "ASCENDING"
        if read.order_by:
            query = query.order_by(read.order_by, direction=direction)
        query = query.order_by("__name__", direction=direction)
        if after:
            boundary: dict[str, object] = {
                "__name__": self.client.collection(read.collection).document(after.id)
            }
            if read.order_by:
                boundary[read.order_by] = after.value
            query = query.start_after(boundary)
        docs = await self._run(lambda: query.limit(limit).get(retry=None, timeout=self.timeout))
        return [Record(doc.id, doc.to_dict() or {}) for doc in docs]

    async def aggregate(
        self, read: Read, operation: Operation, field: str | None, cap: int
    ) -> int | float | None:
        query = self._query(read).limit(cap + 1)
        aggregate = AsyncAggregationQuery(query)
        aggregate.count(alias="matched")
        if field and operation == "sum":
            aggregate.sum(field, alias="metric")
        elif field and operation == "average":
            aggregate.avg(field, alias="metric")
        rows = await self._run(lambda: aggregate.get(retry=None, timeout=self.timeout))
        values = {item.alias: item.value for row in rows for item in row}
        matched = values.get("matched")
        # Some SDK versions surface a protobuf integer zero as a double zero.
        if isinstance(matched, float) and matched.is_integer():
            matched = int(matched)
        if type(matched) is not int or matched < 0:
            raise ServiceError(502, "invalid_aggregation")
        if matched > cap:
            raise ServiceError(422, "aggregation_limit_exceeded")
        if operation == "count":
            return matched
        if operation == "average" and matched == 0:
            return None
        if "metric" not in values:
            raise ServiceError(502, "invalid_aggregation")
        metric: int | float | None = values["metric"]
        return metric
