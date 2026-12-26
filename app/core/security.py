from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from typing import Any

import httpx
import jwt

from app.core.config import Settings
from app.core.exceptions import Forbidden, ServiceError


def unauthorized() -> ServiceError:
    return ServiceError(401, "invalid_token")


class Authenticator:
    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http = http
        self.keys: dict[str, Any] = {}
        self.expires = 0.0
        self.lock = asyncio.Lock()

    async def _key(self, kid: str) -> Any:
        # A single configured source. Unknown kids cannot trigger unlimited network fetches.
        async with self.lock:
            if self.expires <= time.monotonic():
                try:
                    response = await self.http.get(self.settings.jwt_jwks_url)
                    response.raise_for_status()
                    keys = {
                        entry["kid"]: jwt.PyJWK.from_dict(entry, algorithm="RS256").key
                        for entry in response.json()["keys"]
                        if entry.get("kty") == "RSA" and entry.get("use", "sig") == "sig"
                        and entry.get("alg", "RS256") == "RS256"
                    }
                    if not keys:
                        raise ValueError
                except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, jwt.PyJWTError):
                    raise ServiceError(503, "identity_provider_unavailable") from None
                self.keys = keys
                self.expires = time.monotonic() + 300
            if kid not in self.keys:
                raise unauthorized()
            return self.keys[kid]

    async def authenticate(self, header: str) -> str:
        scheme, _, token = header.partition(" ")
        if (scheme.lower() != "bearer" or not token or not token.isascii()
            or len(token) > 8192 or any(c.isspace() for c in token)):
            raise unauthorized()
        cfg = self.settings
        if cfg.auth_mode == "bearer":
            if not hmac.compare_digest(cfg.mcp_api_key.get_secret_value(), token):
                raise unauthorized()
            subject = "local"
        else:
            try:
                fields = jwt.get_unverified_header(token)
                kid = fields.get("kid")
                if not isinstance(kid, str) or not kid or fields.get("alg") != "RS256":
                    raise unauthorized()
                claims = jwt.decode(
                    token, await self._key(kid), algorithms=["RS256"],
                    issuer=cfg.jwt_issuer, audience=cfg.jwt_audience,
                    options={"require": ["iss", "sub", "aud", "exp"]},
                )
                subject = claims["sub"]
                if not isinstance(subject, str) or not subject.strip() or not subject.isprintable():
                    raise unauthorized()
            except (jwt.PyJWTError, ValueError, TypeError, OverflowError):
                raise unauthorized() from None
            scope = claims.get("scope")
            if not isinstance(scope, str) or cfg.read_scope not in scope.split():
                raise Forbidden()
        identity = f"{cfg.jwt_issuer}\0{subject}"
        return hashlib.sha256(identity.encode()).hexdigest()
