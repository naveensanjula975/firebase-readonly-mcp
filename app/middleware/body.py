"""Enforce an absolute deadline and byte limit before passing a body to either transport."""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING

from app.core.exceptions import ServiceError

if TYPE_CHECKING:
    from starlette.types import Message, Receive


def content_length(raw: str | None, maximum: int) -> int | None:
    if raw is None:
        return None
    if not re.fullmatch(r"[0-9]{1,20}", raw):
        raise ServiceError(400, "invalid_content_length")
    size = int(raw)
    if size > maximum:
        raise ServiceError(413, "request_too_large")
    return size


async def _read(receive: Receive, maximum: int, expected: int | None) -> bytes:
    data = bytearray()
    while True:
        event = await receive()
        if event["type"] == "http.disconnect":
            raise ServiceError(400, "disconnected")
        chunk = event.get("body", b"")
        if len(data) + len(chunk) > maximum:
            raise ServiceError(413, "request_too_large")
        data.extend(chunk)
        if not event.get("more_body", False):
            if expected is not None and len(data) != expected:
                raise ServiceError(400, "invalid_content_length")
            return bytes(data)


async def bounded_receive(
    receive: Receive, maximum: int, expected: int | None, deadline_seconds: float
) -> Receive:
    try:
        data = await asyncio.wait_for(_read(receive, maximum, expected), deadline_seconds)
    except asyncio.TimeoutError:
        raise ServiceError(408, "request_timeout") from None

    pending = True

    async def replay() -> Message:
        nonlocal pending
        if pending:
            pending = False
            return {"type": "http.request", "body": data, "more_body": False}
        return await receive()

    return replay
