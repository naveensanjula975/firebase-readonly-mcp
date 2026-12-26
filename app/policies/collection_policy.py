from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.policies.field_policy import FieldType, operators, public_name

Operation = Literal["count", "sum", "average"]


class CollectionPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    description: str = Field(min_length=1, max_length=512)
    fields: dict[str, FieldType] = Field(min_length=1, max_length=64)
    filterable_fields: list[str] = []
    sortable_fields: list[str] = []
    aggregatable_fields: list[str] = []
    allowed_aggregations: list[Operation] = []
    max_limit: int = Field(50, ge=1, le=50)
    max_filters: int = Field(1, ge=0, le=5)

    @model_validator(mode="after")
    def validate_fields(self) -> Self:
        if not all(public_name(field) for field in self.fields):
            raise ValueError("Unsafe field")
        for names in (self.filterable_fields, self.sortable_fields, self.aggregatable_fields):
            if not set(names) <= self.fields.keys() or len(names) != len(set(names)):
                raise ValueError("Unknown or repeated field")
        if any(self.fields[f] == "string[]" for f in self.sortable_fields):
            raise ValueError("Sorting on arrays is disabled")
        if any(self.fields[f] != "number" for f in self.aggregatable_fields):
            raise ValueError("Only numeric fields can be aggregated")
        if set(self.allowed_aggregations) - {"count"} and not self.aggregatable_fields:
            raise ValueError("Numeric aggregations require approved fields")
        return self

    def supported_filters(self) -> dict[str, list[str]]:
        result = {}
        for name in self.filterable_fields:
            choices = operators(self.fields[name])
            if name not in self.sortable_fields:
                choices = [op for op in choices if op in {"==", "in", "array-contains"}]
            if self.max_filters:
                result[name] = choices
        return result
