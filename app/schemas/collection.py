from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.policies.collection_policy import CollectionPolicy
from app.policies.field_policy import IDENTIFIER

Name = Annotated[str, Field(pattern=IDENTIFIER)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Empty(Input):
    pass


class CollectionInput(Input):
    collection: Name


class CollectionSummary(BaseModel):
    name: str
    description: str


class Collections(BaseModel):
    collections: list[CollectionSummary]


class Description(CollectionPolicy):
    collection: str
    supported_filters: dict[str, list[str]]
