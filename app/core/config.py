from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _https_url(value: str) -> bool:
    url = urlsplit(value)
    return bool(
        url.scheme == "https" and url.hostname and "@" not in url.netloc
        and not url.fragment and not url.query and not any(c.isspace() for c in value)
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="forbid", hide_input_in_errors=True, frozen=True
    )
    app_name: str = "Firebase Read-Only MCP"
    app_env: Literal["development", "staging", "production"] = "development"
    app_host: str = "127.0.0.1"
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
        if not self.allowed_hosts or any(
            not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", host) for host in self.allowed_hosts
        ):
            raise ValueError("Set explicit allowed hostnames without ports")
        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or "@" in parsed.netloc or "*" in origin or origin != f"{parsed.scheme}://{parsed.netloc}"
                or (self.auth_mode == "oauth" and not _https_url(origin))):
                raise ValueError("Invalid allowed origin")
        if self.auth_mode == "bearer":
            if self.app_env != "development" or not re.fullmatch(r"[A-Za-z0-9._~+/-]{32,256}={0,2}", token):
                raise ValueError("Development requires a strong bearer token")
        elif (token or not self.jwt_audience.strip() or not _https_url(self.jwt_issuer)
              or not _https_url(self.jwt_jwks_url)):
            raise ValueError("OAuth requires HTTPS issuer, JWKS and audience, without a static key")
        if self.redis_enabled:
            redis = urlsplit(self.redis_url.get_secret_value())
            if (not redis.hostname or redis.query or redis.scheme not in {"redis", "rediss"}
                or (self.app_env != "development" and redis.scheme != "rediss")):
                raise ValueError("Invalid Redis URL or missing TLS")
        if self.firestore_auth_mode == "emulator":
            address = self.firestore_emulator_host
            if (self.app_env != "development" or not self.firebase_project_id.startswith("demo-")
                or not re.fullmatch(r"(127\.0\.0\.1|localhost|host\.docker\.internal):[1-9][0-9]{0,4}", address)
                or int(address.split(":")[1]) > 65535 or self.firestore_reader_service_account):
                raise ValueError("Use an explicit local emulator and a demo project")
        else:
            if (self.app_env == "development" or self.firebase_project_id.startswith("demo-")
                or self.firebase_project_id != self.expected_project_id
                or self.firestore_emulator_host or os.getenv("FIRESTORE_EMULATOR_HOST")
                or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
                or not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z0-9-]+\.iam\.gserviceaccount\.com",
                                    self.firestore_reader_service_account)):
                raise ValueError("Cloud requires a pinned project and dedicated reader, without overrides")
        return self
