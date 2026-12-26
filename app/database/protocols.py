from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from app.policies.field_policy import Operation


@dataclass(frozen=True)
class Record:
    id: str
    fields: dict[str, Any]


@dataclass(frozen=True)
class Predicate:
    field: str
    op: str
    value: object


@dataclass(frozen=True)
class Read:
    collection: str
    fields: tuple[str, ...]
    filters: tuple[Predicate, ...] = ()
    order_by: str | None = None
    descending: bool = False


@dataclass(frozen=True)
class Position:
    id: str
    value: object = None


class Reader(Protocol):
    async def ready(self, collection: str) -> None: ...

    async def get(self, read: Read, document_id: str) -> Record | None: ...

    async def page(self, read: Read, limit: int, after: Position | None) -> list[Record]: ...

    async def aggregate(
        self, read: Read, operation: Operation, field: str | None, cap: int
    ) -> int | float | None: ...
