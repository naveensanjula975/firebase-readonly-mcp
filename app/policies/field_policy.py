from __future__ import annotations

import re
from typing import Literal

Operation = Literal["count", "sum", "average"]
FieldType = Literal["string", "number", "boolean", "datetime", "string[]"]
IDENTIFIER = r"^[A-Za-z][A-Za-z0-9_]{0,63}$"
DOCUMENT_ID = r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}$"
SENSITIVE = re.compile(
    r"password|passwd|secret|token|credential|apikey|authorization|privatekey|"
    r"card|cvv|cvc|accountnumber|routingnumber|iban|ssn|email|phone|address|"
    r"birth|fullname|firstname|lastname|socialsecurity|personal|passport|taxid|"
    r"session|cookie|refreshtoken|signature|pin$|pwd|mobile|bank|billing|dob$|medical|residence"
)


def public_name(name: str) -> bool:
    return bool(re.fullmatch(IDENTIFIER, name)) and not SENSITIVE.search(
        name.replace("_", "").lower()
    )


def valid_id(value: str) -> bool:
    return bool(re.fullmatch(DOCUMENT_ID, value)) and not (
        value.startswith("__") and value.endswith("__")
    )


def operators(kind: FieldType) -> list[str]:
    if kind == "string[]":
        return ["array-contains"]
    allowed = ["==", "!=", "in"]
    if kind != "boolean":
        allowed.extend([">", ">=", "<", "<="])
    return allowed
