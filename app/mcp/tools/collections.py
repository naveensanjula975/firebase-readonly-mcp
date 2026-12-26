from app.schemas.collection import CollectionInput, Collections, Description, Empty
from app.services import Services


async def list_collections(services: Services, args: Empty) -> Collections:
    return services.collections.list_collections(args)


async def describe_collection(services: Services, args: CollectionInput) -> Description:
    return services.collections.describe(args)
