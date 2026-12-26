from unittest.mock import MagicMock

import pytest

from app.database import firebase
from tests.unit.test_config import validate


@pytest.fixture
def cloud(settings):
    return validate(
        settings, app_env="staging", auth_mode="oauth", mcp_api_key="", allowed_origins=[],
        jwt_issuer="https://issuer.invalid", jwt_audience="report",
        jwt_jwks_url="https://issuer.invalid/keys", firebase_project_id="reports-only",
        expected_project_id="reports-only", firestore_auth_mode="impersonation",
        firestore_emulator_host="",
        firestore_reader_service_account="reader@reports-only.iam.gserviceaccount.com",
    )


def test_failed_impersonation_never_uses_source(cloud, monkeypatch):
    source, reader = MagicMock(), MagicMock()
    factory = MagicMock(return_value=reader)
    monkeypatch.setattr(firebase.google.auth, "default", lambda **kwargs: (source, None))
    monkeypatch.setattr(firebase.impersonated_credentials, "Credentials", factory)
    reader.refresh.side_effect = RuntimeError("no delegation")
    with pytest.raises(RuntimeError, match="no delegation"):
        firebase._reader_credentials(cloud)
    assert factory.call_args.kwargs["target_principal"] == cloud.firestore_reader_service_account
    source.refresh.assert_not_called()


def test_reader_identity_must_match(cloud, monkeypatch):
    reader = MagicMock(service_account_email="unexpected@example.invalid")
    monkeypatch.setattr(firebase.compute_engine, "Credentials", lambda **kwargs: reader)
    attached = validate(cloud, firestore_auth_mode="attached")
    with pytest.raises(RuntimeError, match="Unexpected reader identity"):
        firebase._reader_credentials(attached)
    reader.service_account_email = attached.firestore_reader_service_account
    assert firebase._reader_credentials(attached) is reader


async def test_cloud_authentication_failure_is_sanitized(cloud, monkeypatch):
    failure = MagicMock(side_effect=RuntimeError("private_provider_response"))
    client = MagicMock()
    monkeypatch.setattr(firebase, "_reader_credentials", failure)
    monkeypatch.setattr(firebase, "AsyncClient", client)
    with pytest.raises(RuntimeError, match="reader authentication failed") as error:
        async with firebase.firestore_client(cloud):
            pytest.fail("failed credentials must stop startup")
    assert "private_provider_response" not in str(error.value)
    assert error.value.__suppress_context__
    client.assert_not_called()
