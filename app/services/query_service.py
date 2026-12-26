from __future__ import annotations

from app.core.exceptions import Forbidden, InvalidQuery, ServiceError
from app.database.protocols import Read, Reader
from app.schemas.query import Aggregate, AggregateInput, CountInput, Filter
from app.services.collection_service import CollectionService
from app.utils.filters import validate_filters
from app.utils.serialization import numeric


class QueryService:
    def __init__(self, collections: CollectionService, reader: Reader, cap: int) -> None:
        self.collections = collections
        self.reader = reader
        self.cap = cap

    def prepare(
        self, collection: str, filters: list[Filter], order_by: str | None = None,
        direction: str = "asc",
    ) -> Read:
        policy = self.collections.require(collection)
        if order_by and order_by not in policy.sortable_fields:
            raise Forbidden()
        if len(filters) > policy.max_filters:
            raise InvalidQuery()
        predicates, sort = validate_filters(
            filters, policy.fields, policy.get_supported_filters(), order_by
        )
        return Read(collection, tuple(policy.fields), predicates, sort, direction == "desc")

    async def count(self, request: CountInput) -> Aggregate:
        return await self.aggregate(AggregateInput(**request.model_dump(), operation="count"))

    async def aggregate(self, request: AggregateInput) -> Aggregate:
        policy = self.collections.require(request.collection)
        if request.operation not in policy.allowed_aggregations:
            raise Forbidden()
        if request.operation == "count":
            if request.field is not None:
                raise InvalidQuery()
        elif request.field not in policy.aggregatable_fields:
            raise Forbidden()
        read = self.prepare(request.collection, request.filters)
        value = await self.reader.aggregate(read, request.operation, request.field, self.cap)
        if not (value is None and request.operation == "average") and not numeric(value):
            raise ServiceError(502, "invalid_aggregation")
        return Aggregate(operation=request.operation, field=request.field, value=value)
