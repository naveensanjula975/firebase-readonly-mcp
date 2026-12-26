from app.core.exceptions import Forbidden
from app.policies.collection_policy import CollectionPolicy
from app.schemas.collection import (
    CollectionInput,
    Collections,
    CollectionSummary,
    Description,
    Empty,
)


class CollectionService:
    def __init__(self, policies: dict[str, CollectionPolicy]) -> None:
        self.policies = policies

    def require(self, name: str) -> CollectionPolicy:
        if name not in self.policies:
            raise Forbidden()
        return self.policies[name]

    def list_collections(self, request: Empty) -> Collections:
        return Collections(collections=[
            CollectionSummary(name=name, description=policy.description)
            for name, policy in sorted(self.policies.items())
        ])

    def describe(self, request: CollectionInput) -> Description:
        policy = self.require(request.collection)
        return Description(
            collection=request.collection,
            supported_filters=policy.get_supported_filters(),
            **policy.model_dump(),
        )
