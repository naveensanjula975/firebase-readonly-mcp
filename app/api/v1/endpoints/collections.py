from fastapi import APIRouter

from app.api.dependencies import ServiceDependency
from app.schemas.collection import CollectionInput, Collections, Description, Empty, Name

router = APIRouter()


@router.get("/collections")
async def list_collections(services: ServiceDependency) -> Collections:
    return services.collections.list_collections(Empty())


@router.get("/collections/{name}/schema")
async def describe_collection(name: Name, services: ServiceDependency) -> Description:
    return services.collections.describe(CollectionInput(collection=name))
