import asyncio
import secrets
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.core.exceptions import Forbidden, ServiceError
from app.core.security import Authenticator, _signing_keys, _subject


class IdentityChecks(unittest.IsolatedAsyncioTestCase):
    async def test_local_credential(self):
        secret = secrets.token_urlsafe(48)
        cfg = SimpleNamespace(
            auth_mode="bearer", jwt_issuer="", mcp_api_key=SimpleNamespace(get_secret_value=lambda: secret)
        )
        auth = Authenticator(cfg, None)
        actor = await auth.authenticate("Bearer " + secret)
        self.assertEqual(actor, await auth.authenticate("bearer " + secret))
        self.assertNotIn(secret, actor)
        for invalid in ("", "Bearer ", "Basic " + secret, "Bearer  " + secret, "Bearer ą",
                        "Bearer " + "x" * 8193, "Bearer invalid"):
            with self.assertRaisesRegex(ServiceError, "invalid_token"):
                await auth.authenticate(invalid)

    def test_signed_claim_requirements(self):
        claims = {"sub": "reader", "scope": "openid firestore.read"}
        self.assertEqual(_subject(claims, "firestore.read"), "reader")
        for sub in (None, {}, 3, "   ", "test\n"):
            with self.assertRaisesRegex(ServiceError, "invalid_token"):
                _subject(claims | {"sub": sub}, "firestore.read")
        for scope in (None, ["firestore.read"], "firestore.readonly", "firestore"):
            with self.assertRaises(Forbidden):
                _subject(claims | {"scope": scope}, "firestore.read")

    def test_only_unique_public_verification_keys(self):
        key = {"kid": "one", "kty": "RSA"}
        ignored = [{"kty": "EC"}, key | {"use": "enc"}, key | {"alg": "RS512"},
                   key | {"key_ops": ["encrypt"]}]
        self.assertEqual(_signing_keys({"keys": [*ignored, key]}), {"one": key})
        for keys in ([], ignored, [key, key], [key | {"kid": ""}], [key | {"d": "private"}],
                     [key] * 129, {}):
            with self.assertRaises(ValueError):
                _signing_keys({"keys": keys})

    async def test_refresh_coalesces_and_never_serves_expired_keys_on_failure(self):
        auth = Authenticator(None, None)
        fetch = AsyncMock(side_effect=[
            {"one": "old"}, ServiceError(503, "identity_provider_unavailable"), {"two": "new"}
        ])
        with patch.object(auth, "_fetch_keys", fetch):
            results = await asyncio.gather(*(auth._key("one") for _ in range(10)))
            self.assertEqual(results, ["old"] * 10)
            with self.assertRaisesRegex(ServiceError, "invalid_token"):
                await auth._key("unknown")
            self.assertEqual(fetch.await_count, 1)
            auth.expires = 0
            for _ in range(3):
                with self.assertRaisesRegex(ServiceError, "identity_provider_unavailable"):
                    await auth._key("one")
            self.assertEqual(fetch.await_count, 2)
            auth.retry_after = 0
            self.assertEqual(await auth._key("two"), "new")
            with self.assertRaisesRegex(ServiceError, "invalid_token"):
                await auth._key("one")
