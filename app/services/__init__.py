from dataclasses import dataclass

from app.services.collection_service import CollectionService
from app.services.document_service import DocumentService
from app.services.query_service import QueryService


@dataclass(frozen=True)
class Services:
    collections: CollectionService
    documents: DocumentService
    queries: QueryService
