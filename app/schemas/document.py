from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.policies.field_policy import DOCUMENT_ID, valid_id
from app.schemas.collection import CollectionInput, Name


class DocumentInput(CollectionInput):
    document_id: str = Field(pattern=DOCUMENT_ID)

    @field_validator("document_id")
    @classmethod
    def check_id(cls, value: str) -> str:
        if not valid_id(value):
            raise ValueError("Invalid document ID")
        return value


class PageInput(CollectionInput):
    limit: Annotated[int, Field(ge=1, le=50)] | None = None
    cursor: Annotated[str, Field(min_length=1, max_length=4096)] | None = None
    order_by: Name | None = None
    direction: Literal["asc", "desc"] = "asc"


class Document(BaseModel):
    id: str
    fields: dict[str, str | bool | int | float | list[str]]


class Page(BaseModel):
    documents: list[Document]
    next_cursor: str | None
