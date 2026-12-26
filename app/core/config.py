from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.network import hostname, validate_proxies, web_url
from app.database.target import validate_target


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="forbid", hide_input_in_errors=True, frozen=True
    )
    app_name: str = "Firebase Read-Only MCP"
    app_env: Literal["development", "staging", "production"] = "development"
    app_host: str = "127.0.0.1"
    forwarded_allow_ips: str = ""
    app_port: int = Field(8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    firebase_project_id: str = Field("demo-firebase-mcp", pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    expected_project_id: str = ""
    firestore_database_id: str = Field("(default)", pattern=r"^(\(default\)|[a-z][a-z0-9-]{2,61}[a-z0-9])$")
    firestore_auth_mode: Literal["emulator", "impersonation", "attached"] = "emulator"
    firestore_emulator_host: str = "127.0.0.1:8080"
    firestore_reader_service_account: str = ""
    mcp_path: str = Field("/mcp", pattern=r"^/[a-zA-Z0-9_-]+$")
    auth_mode: Literal["bearer", "oauth"] = "bearer"
    mcp_api_key: SecretStr = SecretStr("")
    cursor_signing_key: SecretStr
    cursor_ttl_seconds: int = Field(900, ge=1, le=3600)
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    allowed_origins: list[str] = ["http://127.0.0.1:8000", "http://localhost:8000"]
    jwt_issuer: str = ""
    jwt_audience: str = ""
    jwt_jwks_url: str = ""
    read_scope: str = Field("firestore.read", pattern=r"^[A-Za-z0-9.:/_-]+$")
    default_page_size: int = Field(20, ge=1, le=50)
    max_page_size: int = Field(50, ge=1, le=50)
    query_timeout_seconds: float = Field(10, gt=0, le=30)
    rate_limit_per_minute: int = Field(60, ge=1, le=10000)
    db_concurrency: int = Field(8, ge=1, le=100)
    request_body_timeout_seconds: float = Field(10, gt=0, le=60)
    max_request_bytes: int = Field(32768, ge=1024, le=1048576)
    max_response_bytes: int = Field(524288, ge=4096, le=4194304)
    max_aggregation_rows: int = Field(10000, ge=1, le=100000)
    collection_policy_path: Path = Path("config/collections.json")
    redis_enabled: bool = False
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")

    @model_validator(mode="after")
    def check_environment(self) -> Self:
        key = self.cursor_signing_key.get_secret_value()
        token = self.mcp_api_key.get_secret_value()
        if len(key.strip()) < 32 or key == token:
            raise ValueError("Set an independent cursor key of at least 32 characters")
        if self.default_page_size > self.max_page_size:
            raise ValueError("Default page size exceeds maximum")
        if self.mcp_path in {"/api", "/docs", "/redoc", "/health", "/ready"}:
            raise ValueError("Reserved MCP path")
        if not self.allowed_hosts or not all(map(hostname, self.allowed_hosts)):
            raise ValueError("Set explicit allowed hostnames without ports")
        validate_proxies(self.forwarded_allow_ips)
        for origin in self.allowed_origins:
            if not web_url(origin, origin=True, https_only=self.auth_mode == "oauth"):
                raise ValueError("Invalid allowed origin")
        if self.auth_mode == "bearer":
            if self.app_env != "development" or not re.fullmatch(r"[A-Za-z0-9._~+/-]{32,256}={0,2}", token):
                raise ValueError("Development requires a strong bearer token")
        elif (token or not self.jwt_audience.strip() or not web_url(self.jwt_issuer)
              or not web_url(self.jwt_jwks_url)):
            raise ValueError("OAuth requires HTTPS issuer, JWKS and audience, without a static key")
        if self.redis_enabled:
            redis = urlsplit(self.redis_url.get_secret_value())
            if (not redis.hostname or redis.query or redis.fragment or redis.port == 0
                or not re.fullmatch(r"/?[0-9]*", redis.path)
                or redis.scheme not in {"redis", "rediss"}
                or (self.app_env != "development" and redis.scheme != "rediss")):
                raise ValueError("Invalid Redis URL or missing TLS")
        validate_target(self)
        return self
