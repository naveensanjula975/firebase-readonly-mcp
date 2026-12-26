from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from typing import TYPE_CHECKING, Any

from app.core.exceptions import Forbidden, ServiceError

if TYPE_CHECKING:
    import httpx

    from app.core.config import Settings


def unauthorized() -> ServiceError:
    return ServiceError(401, "invalid_token")


def _bearer(header: str) -> str:
    scheme, _, token = header.partition(" ")
    if (
        scheme.lower() != "bearer"
        or not token
        or not token.isascii()
        or len(token) > 8192
        or any(c.isspace() for c in token)
    ):
        raise unauthorized()
    return token


def _subject(claims: dict[str, Any], required_scope: str) -> str:
    """Check application claims only after the JWT has been verified."""
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip() or not subject.isprintable():
        raise unauthorized()
    scope = claims.get("scope")
    if not isinstance(scope, str) or required_scope not in scope.split():
        raise Forbidden()
    return subject


def _signing_keys(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    entries = document["keys"]
    if not isinstance(entries, list) or len(entries) > 128:
        raise ValueError("Invalid key set")
    keys = {}
    for entry in entries:
        if (
            entry.get("kty") != "RSA"
            or entry.get("use", "sig") != "sig"
            or entry.get("alg", "RS256") != "RS256"
            or not isinstance(entry.get("key_ops", []), list)
            or "verify" not in entry.get("key_ops", ["verify"])
        ):
            continue
        kid = entry.get("kid")
        if not isinstance(kid, str) or not kid or kid in keys or "d" in entry:
            raise ValueError("Invalid signing key")
        keys[kid] = entry
    if not keys:
        raise ValueError("No signing keys")
    return keys


class Authenticator:
    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http = http
        self.keys: dict[str, Any] = {}
        self.expires = 0.0
        self.retry_after = 0.0
        self.lock = asyncio.Lock()

    async def _fetch_keys(self) -> dict[str, Any]:
        import httpx
        import jwt
        from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

        try:
            payload = bytearray()
            async with self.http.stream(
                "GET", self.settings.jwt_jwks_url, follow_redirects=False,
                headers={"Accept-Encoding": "identity"},
            ) as response:
                response.raise_for_status()
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise ValueError
                async for chunk in response.aiter_bytes():
                    if len(payload) + len(chunk) > 262144:
                        raise ValueError
                    payload.extend(chunk)
            keys = {}
            for kid, entry in _signing_keys(json.loads(payload)).items():
                key = jwt.PyJWK.from_dict(entry, algorithm="RS256").key
                if not isinstance(key, RSAPublicKey) or key.key_size < 2048:
                    raise ValueError
                keys[kid] = key
            return keys
        except (
            httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError,
            RecursionError, OverflowError, jwt.PyJWTError,
        ):
            raise ServiceError(503, "identity_provider_unavailable") from None

    async def _key(self, kid: str) -> Any:
        # Coalesce concurrent refreshes. An outage must not queue a new fetch per caller.
        async with self.lock:
            now = time.monotonic()
            if self.expires <= now:
                if now < self.retry_after:
                    raise ServiceError(503, "identity_provider_unavailable")
                try:
                    self.keys = await asyncio.wait_for(self._fetch_keys(), 5)
                except (asyncio.TimeoutError, ServiceError):
                    self.retry_after = time.monotonic() + 5
                    raise ServiceError(503, "identity_provider_unavailable") from None
                self.expires = time.monotonic() + 300
            if kid not in self.keys:
                raise unauthorized()
            return self.keys[kid]

    async def _oauth_subject(self, token: str) -> str:
        import jwt

        cfg = self.settings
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
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError):
            raise unauthorized() from None
        return _subject(claims, cfg.read_scope)

    async def authenticate(self, header: str) -> str:
        token = _bearer(header)
        cfg = self.settings
        if cfg.auth_mode == "bearer":
            if not hmac.compare_digest(cfg.mcp_api_key.get_secret_value(), token):
                raise unauthorized()
            subject = "local"
        else:
            subject = await self._oauth_subject(token)
        identity = f"{cfg.jwt_issuer}\0{subject}"
        return hashlib.sha256(identity.encode()).hexdigest()
