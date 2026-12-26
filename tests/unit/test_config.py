from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.policies.collection_policy import CollectionPolicy
from app.policies.loader import load_policies


def validate(settings, **overrides):
    return Settings(_env_file=None, **(settings.model_dump() | overrides))


@pytest.mark.parametrize("bad", [
    {"app_env": "production"}, {"firestore_emulator_host": "example.org:80"},
    {"firebase_project_id": "real-project"}, {"cursor_signing_key": ""},
    {"mcp_api_key": ""}, {"mcp_api_key": "s" * 40}, {"max_page_size": 51},
    {"max_page_size": 5}, {"allowed_hosts": ["*"]}, {"allowed_origins": ["null"]},
    {"auth_mode": "oauth"}, {"firestore_auth_mode": "attached"},
    {"forwarded_allow_ips": "*"}, {"forwarded_allow_ips": "0.0.0.0/0"},
    {"request_body_timeout_seconds": 0}, {"allowed_origins": ["http://localhost:75000"]},
    {"redis_enabled": True, "redis_url": "redis://127.0.0.1/0?ssl_cert_reqs=none"},
    {"mcp_path": "/health"}, {"redis_enabled": True, "redis_url": "http://host"},
])
def test_config(settings, bad):
    with pytest.raises(ValidationError):
        validate(settings, **bad)


def test_cloud_requires_pinned_reader(settings, monkeypatch):
    cloud = dict(
        app_env="production", auth_mode="oauth", mcp_api_key="", allowed_origins=[],
        jwt_issuer="https://issuer.invalid", jwt_audience="report",
        jwt_jwks_url="https://issuer.invalid/keys", firebase_project_id="reports-only",
        expected_project_id="reports-only", firestore_auth_mode="attached",
        firestore_emulator_host="", firestore_reader_service_account="reader@reports-only.iam.gserviceaccount.com",
    )
    assert validate(settings, **cloud).app_env == "production"
    for invalid in [
        {"expected_project_id": "other"}, {"firestore_auth_mode": "emulator"},
        {"auth_mode": "bearer", "mcp_api_key": "x" * 36},
        {"jwt_issuer": "http://issuer.invalid"}, {"firestore_reader_service_account": ""},
        {"redis_enabled": True}, {"firestore_emulator_host": "localhost:8080"},
    ]:
        with pytest.raises(ValidationError):
            validate(settings, **(cloud | invalid))
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", "localhost:8080")
    with pytest.raises(ValidationError):
        validate(settings, **cloud)


@pytest.mark.parametrize("change", [
    {"fields": {"api_token": "string"}}, {"sortable_fields": ["missing"]},
    {"filterable_fields": ["name", "name"]}, {"aggregatable_fields": ["name"]},
    {"allowed_aggregations": ["average"]}, {"max_limit": 51},
    {"fields": {"tags": "string[]"}, "sortable_fields": ["tags"]},
])
def test_invalid_policy(change):
    with pytest.raises(ValidationError):
        CollectionPolicy.model_validate({"description": "Test", "fields": {"name": "string"}} | change)


def test_policy_loader(tmp_path):
    products = load_policies(Path("config/collections.json"))["products"]
    assert "active" in products.get_supported_filters()
    file = tmp_path / "policy.json"
    for invalid in ('{"a": {}, "a": {}}', '{}', '{"a/b": {}}'):
        file.write_text(invalid)
        with pytest.raises(ValueError):
            load_policies(file)


def test_env_template_fails_until_keys_are_set(settings, tmp_path):
    source = Path(".env.example").read_text()
    env = tmp_path / ".env"
    env.write_text(source)
    with pytest.raises(ValidationError):
        Settings(_env_file=env)
    env.write_text(
        source.replace("MCP_API_KEY=\n", "MCP_API_KEY=" + "a" * 40 + "\n")
        .replace("CURSOR_SIGNING_KEY=\n", "CURSOR_SIGNING_KEY=" + "b" * 40 + "\n")
    )
    configured = Settings(_env_file=env)
    assert configured.app_host == "127.0.0.1"
    assert configured.firestore_auth_mode == "emulator"
    assert configured.default_page_size == 20
