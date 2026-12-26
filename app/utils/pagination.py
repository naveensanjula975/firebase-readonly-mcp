from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from app.core.exceptions import ServiceError
from app.database.protocols import Position
from app.policies.field_policy import valid_id


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _digest(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False
    ).encode()


class Cursors:
    def __init__(self, key: str, ttl: int) -> None:
        self.key = key.encode()
        self.ttl = ttl

    def _mac(self, payload: str, binding: object) -> str:
        context = hashlib.sha256(_digest(binding)).digest()
        return _encode(hmac.digest(self.key, context + payload.encode("ascii"), "sha256"))

    def issue(self, position: Position, binding: object) -> str:
        payload = _encode(_digest([int(time.time()) + self.ttl, position.id, position.value]))
        return f"{payload}.{self._mac(payload, binding)}"

    def verify(self, token: str, binding: object) -> Position:
        try:
            payload, signature = token.split(".")
            if len(token) > 4096 or not hmac.compare_digest(self._mac(payload, binding), signature):
                raise ValueError
            expiry, document_id, value = json.loads(base64.urlsafe_b64decode(payload + "==="))
            if expiry <= time.time() or not valid_id(document_id):
                raise ValueError
            return Position(document_id, value)
        except (ValueError, TypeError, UnicodeError):
            raise ServiceError(400, "invalid_cursor") from None
