from __future__ import annotations

import os

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.api.v1.router import router
from app.core.config import Settings
from app.core.exceptions import ServiceError
from app.core.lifespan import lifespan
from app.database.protocols import Reader
from app.mcp.server import mount_mcp
from app.middleware.authentication import SecurityMiddleware, error_response


def create_app(settings: Settings | None = None, reader: Reader | None = None) -> FastAPI:
    cfg = settings or Settings()
    dev = cfg.app_env == "development"
    app = FastAPI(
        title=cfg.app_name, lifespan=lifespan, redirect_slashes=False,
        docs_url="/docs" if dev else None, redoc_url="/redoc" if dev else None,
        openapi_url="/openapi.json" if dev else None,
    )
    app.state.settings = cfg
    app.state.reader = reader
    app.add_middleware(SecurityMiddleware, settings=cfg)
    app.include_router(router)
    app.state.manager = mount_mcp(app, cfg)

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError) -> JSONResponse:
        return error_response(exc)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def invalid(request: Request, exc: Exception) -> JSONResponse:
        return error_response(ServiceError(422, "invalid_request"))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(ServiceError(exc.status_code, "http_error"))

    return app


if __name__ == "__main__":
    config = Settings()
    uvicorn.run(
        create_app(config), host=config.app_host, port=int(os.getenv("PORT", config.app_port)),
        access_log=False, proxy_headers=bool(config.forwarded_allow_ips),
        forwarded_allow_ips=config.forwarded_allow_ips,
        server_header=False, timeout_graceful_shutdown=45,
    )
