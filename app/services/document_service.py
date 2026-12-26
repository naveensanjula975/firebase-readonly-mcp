from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import InvalidQuery, ServiceError
from app.database.protocols import Position, Record
from app.policies.collection_policy import CollectionPolicy
from app.schemas.document import Document, DocumentInput, Page, PageInput
from app.schemas.query import QueryInput
from app.services.query_service import QueryService
from app.utils.filters import scalar
from app.utils.pagination import Cursors
from app.utils.serialization import project


def _document(record: Record, policy: CollectionPolicy) -> Document:
    return Document(id=record.id, fields=project(record.id, record.fields, policy.fields))


class DocumentService:
    def __init__(self, queries: QueryService, settings: Settings) -> None:
        self.queries = queries
        self.settings = settings
        self.cursors = Cursors(settings.cursor_signing_key.get_secret_value(), settings.cursor_ttl_seconds)

    async def get(self, request: DocumentInput) -> Document:
        policy = self.queries.collections.require(request.collection)
        read = self.queries.prepare(request.collection, [])
        record = await self.queries.reader.get(read, request.document_id)
        if record is None:
            raise ServiceError(404, "document_not_found")
        if record.id != request.document_id:
            raise ServiceError(502, "invalid_record")
        return _document(record, policy)

    async def list_documents(self, request: PageInput, principal: str) -> Page:
        return await self.query(QueryInput(**request.model_dump()), principal)

    async def query(self, request: QueryInput, principal: str) -> Page:
        policy = self.queries.collections.require(request.collection)
        maximum = min(self.settings.max_page_size, policy.max_limit)
        limit = request.limit or min(self.settings.default_page_size, maximum)
        if limit > maximum:
            raise InvalidQuery()
        read = self.queries.prepare(
            request.collection, request.filters, request.order_by, request.direction
        )
        binding = [
            principal, self.settings.read_scope, self.settings.firebase_project_id,
            self.settings.firestore_database_id, policy.model_dump(),
            request.model_dump(exclude={"cursor"}),
        ]
        after = None
        if request.cursor:
            after = self.cursors.verify(request.cursor, binding)
            if read.order_by:
                value = scalar(policy.fields[read.order_by], after.value)
                after = Position(after.id, value)
        records = await self.queries.reader.page(read, limit, after)
        if len(records) > limit:
            raise ServiceError(502, "invalid_page")
        docs = [_document(record, policy) for record in records]
        token = None
        if len(docs) == limit:
            last = docs[-1]
            if read.order_by and read.order_by not in last.fields:
                raise ServiceError(502, "invalid_record")
            position = Position(last.id, last.fields[read.order_by] if read.order_by else None)
            token = self.cursors.issue(position, binding)
        return Page(documents=docs, next_cursor=token)
