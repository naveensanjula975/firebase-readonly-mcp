from app.middleware.request_id import principal
from app.schemas.document import Page
from app.schemas.query import QueryInput
from app.services import Services


async def query_documents(services: Services, args: QueryInput) -> Page:
    return await services.documents.query(args, principal())
