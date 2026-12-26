from __future__ import annotations

import time
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.exceptions import ServiceError
from app.core.network import check_authority
from app.middleware.audit import audit
from app.middleware.body import bounded_receive, content_length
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


class SecurityMiddleware:
    """One boundary for REST, docs and mounted ASGI applications."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def authorize(self, scope: Scope, context: AuditContext) -> int | None:
        cfg = self.settings
        headers = Headers(scope=scope)
        unique_headers = ("host", "origin", "authorization", "content-length", "content-type")
        if any(len(headers.getlist(k)) > 1 for k in unique_headers):
            raise ServiceError(400, "duplicate_header")
        check_authority(
            headers.get("host", ""), headers.get("origin"), cfg.allowed_hosts, cfg.allowed_origins
        )
        if "content-length" in headers and "transfer-encoding" in headers:
            raise ServiceError(400, "invalid_content_length")
        expected = content_length(headers.get("content-length"), cfg.max_request_bytes)
        if len(scope.get("raw_path", b"")) + len(scope.get("query_string", b"")) > cfg.max_request_bytes:
            raise ServiceError(413, "request_too_large")
        path = scope["path"]
        liveness = path == "/health" and scope["method"] == "GET"
        if cfg.auth_mode == "oauth" and scope["scheme"] != "https":
            peer = scope.get("client")
            local_probe = (
                liveness and peer and peer[0] == "127.0.0.1"
                and headers["host"].partition(":")[0] == "127.0.0.1"
            )
            if not local_probe:
                raise ServiceError(403, "https_required")
        if liveness:
            return expected
        if cfg.app_env == "development" and path in {
            "/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"
        }:
            return expected
        state = scope["app"].state
        context.client = await state.auth.authenticate(headers.get("authorization", ""))
        await state.limiter.check(context.client)
        if path == cfg.mcp_path:
            context.action = "mcp"
        if scope["method"] == "POST":
            media = headers.get("content-type", "").split(";")[0].strip().lower()
            if media != "application/json" or "content-encoding" in headers:
                raise ServiceError(415, "json_required")
        return expected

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
                expected = await self.authorize(scope, context)
                replay = await bounded_receive(
                    receive, self.settings.max_request_bytes, expected,
                    self.settings.request_body_timeout_seconds,
                )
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
