from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.config import Settings
from app.database.protocols import Reader, Record
from app.main import create_app


@pytest.fixture
def settings(monkeypatch):
    for key in Settings.model_fields:
        monkeypatch.delenv(key.upper(), raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.delenv("K_SERVICE", raising=False)
    return Settings(_env_file=None, mcp_api_key="m" * 40, cursor_signing_key="s" * 40)


@pytest.fixture
def reader():
    fake = AsyncMock(spec=Reader)
    sample = Record("p1", {"name": "Tea", "price": 3, "password": "private_marker"})
    fake.get.return_value = sample
    fake.page.return_value = [sample]
    fake.aggregate.return_value = 3
    return fake


@pytest.fixture
def app(settings, reader):
    return create_app(settings, reader)


@pytest.fixture
def headers(settings):
    return {"Authorization": f"Bearer {settings.mcp_api_key.get_secret_value()}"}


@pytest.fixture
async def client(app, headers):
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", headers=headers
    ) as session:
        yield session
