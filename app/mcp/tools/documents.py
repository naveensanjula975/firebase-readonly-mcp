from app.middleware.request_id import principal
from app.schemas.document import Document, DocumentInput, Page, PageInput
from app.services import Services


async def get_document(services: Services, args: DocumentInput) -> Document:
    return await services.documents.get(args)


async def list_documents(services: Services, args: PageInput) -> Page:
    return await services.documents.list_documents(args, principal())
