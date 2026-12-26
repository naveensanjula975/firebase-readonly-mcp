import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.exceptions import ServiceError
from app.core.security import Authenticator
from app.main import create_app
from tests.unit.test_config import validate


@pytest.fixture
def oauth(settings):
    return validate(settings, auth_mode="oauth", allowed_origins=[], mcp_api_key="",
                    jwt_issuer="https://issuer.invalid", jwt_audience="reader",
                    jwt_jwks_url="https://issuer.invalid/jwks")


async def test_signed_tokens(oauth):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True) | {"kid": "one"}
    claims = dict(iss=oauth.jwt_issuer, sub="actor", aud="reader", exp=int(time.time()) + 200,
                  scope="openid firestore.read")

    def bearer(signing_key=key, kid="one", **changes):
        return "Bearer " + jwt.encode(claims | changes, signing_key, algorithm="RS256", headers={"kid": kid})

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"keys": [jwk]}))
    async with httpx.AsyncClient(transport=transport) as http:
        auth = Authenticator(oauth, http)
        assert await auth.authenticate(bearer()) != await auth.authenticate(bearer(sub="other"))
        for token in (
            bearer(exp=1), bearer(iss="bad"), bearer(aud="bad"), bearer(other),
            bearer(kid="bad"), bearer(kid=""), bearer(sub=""), "Bearer garbage",
        ):
            with pytest.raises(ServiceError, match="invalid_token"):
                await auth.authenticate(token)
        with pytest.raises(ServiceError, match="access_denied"):
            await auth.authenticate(bearer(scope="firestore.read.extra"))


async def test_jwks_down(oauth):
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    async with httpx.AsyncClient(transport=transport) as http:
        with pytest.raises(ServiceError, match="identity_provider_unavailable"):
            await Authenticator(oauth, http)._key("kid")


async def test_https_and_docs(oauth, reader, monkeypatch):
    cfg = validate(oauth, app_env="production", expected_project_id="reports-only",
                   firebase_project_id="reports-only", firestore_auth_mode="attached",
                   firestore_reader_service_account="reader@reports-only.iam.gserviceaccount.com",
                   firestore_emulator_host="")
    app = create_app(cfg, reader)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        assert (await client.post("/mcp", json={})).status_code == 403
        assert (await client.get("https://localhost/ready")).status_code == 401
        assert all(route.path != "/docs" for route in app.routes)
