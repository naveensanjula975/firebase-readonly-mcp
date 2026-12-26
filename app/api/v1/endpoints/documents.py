from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from app.api.dependencies import ServiceDependency
from app.core.exceptions import InvalidQuery
from app.middleware.request_id import principal
from app.schemas.collection import Name
from app.schemas.document import Document, DocumentInput, Page, PageInput
from app.schemas.query import Aggregate, AggregateInput, QueryInput

router = APIRouter()


@router.get("/collections/{name}/documents")
async def list_documents(
    name: Name, request: Request, services: ServiceDependency,
    limit: Annotated[int | None, Query(ge=1, le=50)] = None,
    cursor: str | None = None, order_by: Name | None = None,
    direction: Literal["asc", "desc"] = "asc",
) -> Page:
    params = request.query_params
    if set(params) - {"limit", "cursor", "order_by", "direction"} or len(params.multi_items()) != len(params):
        raise InvalidQuery()
    page = PageInput(
        collection=name, limit=limit, cursor=cursor, order_by=order_by, direction=direction
    )
    return await services.documents.list_documents(page, principal())


@router.get("/collections/{name}/documents/{id}")
async def get_document(name: Name, id: str, services: ServiceDependency) -> Document:
    return await services.documents.get(DocumentInput(collection=name, document_id=id))


@router.post("/query")
async def query_documents(query: QueryInput, services: ServiceDependency) -> Page:
    return await services.documents.query(query, principal())


@router.post("/aggregate")
async def aggregate_documents(query: AggregateInput, services: ServiceDependency) -> Aggregate:
    return await services.queries.aggregate(query)
