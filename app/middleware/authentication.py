from __future__ import annotations

import re
import time
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.exceptions import Forbidden, ServiceError
from app.middleware.audit import audit
from app.middleware.request_id import AuditContext, current
from app.schemas.response import ErrorResponse


def error_response(error: ServiceError) -> JSONResponse:
    ctx = current.get()
    ctx.result = error.code
    headers = {}
    if error.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if error.status == 429:
        headers["Retry-After"] = "60"
    body = ErrorResponse(error=error.code, request_id=ctx.request_id)
    return JSONResponse(body.model_dump(), status_code=error.status, headers=headers)


async def bounded_receive(receive: Receive, maximum: int) -> Receive:
    data = bytearray()
    while True:
        event = await receive()
        if event["type"] == "http.disconnect":
            raise ServiceError(400, "disconnected")
        data.extend(event.get("body", b""))
        if len(data) > maximum:
            raise ServiceError(413, "request_too_large")
        if not event.get("more_body", False):
            break
    pending = True

    async def replay() -> Message:
        nonlocal pending
        if pending:
            pending = False
            return {"type": "http.request", "body": bytes(data), "more_body": False}
        return await receive()

    return replay


class SecurityMiddleware:
    """One boundary for REST, docs and mounted ASGI applications."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def authorize(self, scope: Scope, context: AuditContext) -> None:
        cfg = self.settings
        headers = Headers(scope=scope)
        unique_headers = ("host", "origin", "authorization", "content-length", "content-type")
        if any(len(headers.getlist(k)) > 1 for k in unique_headers):
            raise ServiceError(400, "duplicate_header")
        host = headers.get("host", "").lower()
        if (not re.fullmatch(r"[a-z0-9.-]+(?::[0-9]{1,5})?", host)
            or host.split(":")[0] not in cfg.allowed_hosts):
            raise ServiceError(400, "invalid_host")
        if "origin" in headers and headers["origin"] not in cfg.allowed_origins:
            raise Forbidden()
        if len(scope.get("raw_path", b"")) + len(scope.get("query_string", b"")) > cfg.max_request_bytes:
            raise ServiceError(413, "request_too_large")
        path = scope["path"]
        if path == "/health" and scope["method"] == "GET":
            return
        if cfg.auth_mode == "oauth" and scope["scheme"] != "https":
            raise ServiceError(403, "https_required")
        if cfg.app_env == "development" and path in {
            "/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"
        }:
            return
        state = scope["app"].state
        context.client = await state.auth.authenticate(headers.get("authorization", ""))
        await state.limiter.check(context.client)
        if path == cfg.mcp_path:
            context.action = "mcp"
        if scope["method"] == "POST":
            media = headers.get("content-type", "").split(";")[0].strip().lower()
            if media != "application/json" or "content-encoding" in headers:
                raise ServiceError(415, "json_required")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.monotonic()
        context = AuditContext()
        reset = current.set(context)
        status = 500
        try:
            response: dict[str, Any] = {}
            body = bytearray()
            oversized = False

            async def collect(message: Message) -> None:
                nonlocal oversized
                if message["type"] == "http.response.start":
                    response.update(message)
                elif message["type"] == "http.response.body" and not oversized:
                    part = message.get("body", b"")
                    if len(body) + len(part) > self.settings.max_response_bytes:
                        oversized = True
                    else:
                        body.extend(part)

            try:
                await self.authorize(scope, context)
                replay = await bounded_receive(receive, self.settings.max_request_bytes)
                await self.app(scope, replay, collect)
                if oversized:
                    raise ServiceError(502, "response_too_large")
                if not response:
                    raise ServiceError(500, "internal_error")
            except Exception as exc:
                error = exc if isinstance(exc, ServiceError) else ServiceError(500, "internal_error")
                body.clear()
                response.clear()
                oversized = False
                await error_response(error)(scope, receive, collect)
            status = response["status"]
            headers = MutableHeaders(scope=response)
            headers["x-request-id"] = context.request_id
            headers["cache-control"] = "no-store"
            headers["x-content-type-options"] = "nosniff"
            await send(response)
            await send({"type": "http.response.body", "body": bytes(body)})
        finally:
            audit(context, scope, status, start)
            current.reset(reset)
