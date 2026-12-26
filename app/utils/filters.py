from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Protocol, cast

from app.core.exceptions import Forbidden, InvalidQuery
from app.database.protocols import Predicate
from app.policies.field_policy import FieldType
from app.utils.serialization import numeric, safe_text


class FilterLike(Protocol):
    @property
    def field(self) -> str: ...

    @property
    def op(self) -> str: ...

    @property
    def value(self) -> object: ...


LOWER = {">", ">="}
UPPER = {"<", "<="}
INEQUALITY = LOWER | UPPER | {"!="}
DATE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)")


def scalar(kind: FieldType, value: object) -> object:
    if kind == "datetime" and isinstance(value, str) and DATE.fullmatch(value):
        try:
            if value.endswith("Z"):
                value = value[:-1] + "+00:00"
            if int(value[-2:]) > 59:
                raise InvalidQuery()
            return datetime.fromisoformat(value).astimezone(timezone.utc)
        except (ValueError, OverflowError):
            raise InvalidQuery() from None
    if kind == "boolean" and type(value) is bool:
        return value
    if kind == "number" and numeric(value):
        return value
    if kind in ("string", "string[]") and safe_text(value):
        return value
    raise InvalidQuery()


def validate_filters(
    filters: Sequence[FilterLike],
    fields: dict[str, FieldType],
    allowed: dict[str, list[str]],
    order_by: str | None,
) -> tuple[tuple[Predicate, ...], str | None]:
    predicates = []
    range_field = None
    seen: dict[str, set[str]] = {}
    disjunctive = False
    for item in filters:
        field, op, raw = item.field, item.op, item.value
        if field not in allowed or op not in allowed[field]:
            raise Forbidden()
        prior = seen.setdefault(field, set())
        if prior and not (
            (op in LOWER and prior <= UPPER) or (op in UPPER and prior <= LOWER)
        ):
            raise InvalidQuery()
        prior.add(op)
        if op in INEQUALITY:
            if range_field and range_field != field:
                raise InvalidQuery()
            range_field = field
        if op in {"in", "array-contains"}:
            if disjunctive:
                raise InvalidQuery()
            disjunctive = True
        kind = fields[field]
        if op == "in":
            if not isinstance(raw, list):
                raise InvalidQuery()
            value: object = [scalar(kind, entry) for entry in raw]
        else:
            value = scalar(kind, raw)
        predicates.append(Predicate(field, op, value))
    if range_field and order_by and order_by != range_field:
        raise InvalidQuery()
    if range_field and len(seen[range_field]) == 2:
        low = next(p for p in predicates if p.op in LOWER)
        high = next(p for p in predicates if p.op in UPPER)
        if cast(Any, low.value) > high.value or (
            low.value == high.value and (low.op == ">" or high.op == "<")
        ):
            raise InvalidQuery()
    return tuple(predicates), order_by or range_field
