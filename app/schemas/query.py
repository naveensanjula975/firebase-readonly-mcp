from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.policies.field_policy import Operation
from app.schemas.collection import CollectionInput, Input, Name
from app.schemas.document import PageInput

Scalar = Annotated[str, Field(max_length=256)] | bool | int | float


class Filter(Input):
    field: Name
    op: Literal["==", "!=", ">", ">=", "<", "<=", "in", "array-contains"]
    value: Scalar | Annotated[list[Scalar], Field(min_length=1, max_length=10)]


Filters = Annotated[list[Filter], Field(max_length=5)]


class QueryInput(PageInput):
    filters: Filters = []


class CountInput(CollectionInput):
    filters: Filters = []


class AggregateInput(CountInput):
    operation: Operation
    field: Name | None = None


class Aggregate(BaseModel):
    operation: Operation
    field: str | None
    value: int | float | None
