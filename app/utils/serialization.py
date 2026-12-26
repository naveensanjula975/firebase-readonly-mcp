from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

from app.core.exceptions import ServiceError
from app.policies.field_policy import FieldType, valid_id

SENSITIVE_VALUE = re.compile(
    r"(?i)bearer\s+|-----begin .*key|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    r"\b\d{3}-\d{2}-\d{4}\b|(?:\+?\d[ ().-]?){10,19}|"
    r"(?:password|token|secret|api[_-]?key)\s*[:=]|"
    r"eyJ[\w-]+\.[\w-]+\.[\w-]+|AIza[\w-]{30,}"
)


def numeric(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return -(2**63) <= value < 2**63
    return isinstance(value, float) and math.isfinite(value)


def safe_text(value: object) -> bool:
    return (
        isinstance(value, str) and len(value) <= 256
        and value.isprintable() and not SENSITIVE_VALUE.search(value)
    )


def serialize(value: Any, kind: FieldType) -> Any:
    if kind == "boolean" and type(value) is bool:
        return value
    if kind == "number" and numeric(value):
        return value
    if kind == "string" and safe_text(value):
        return value
    if kind == "string[]" and isinstance(value, list) and len(value) <= 32 and all(map(safe_text, value)):
        return value
    if kind == "datetime" and isinstance(value, datetime) and value.utcoffset() is not None:
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    raise ServiceError(502, "invalid_record")


def project(
    document_id: str, data: dict[str, Any], fields: dict[str, FieldType]
) -> dict[str, Any]:
    if not valid_id(document_id) or not safe_text(document_id):
        raise ServiceError(502, "invalid_record")
    return {name: serialize(data[name], kind) for name, kind in fields.items() if name in data}
