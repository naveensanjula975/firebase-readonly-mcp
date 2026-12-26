from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import google.auth
from google.auth import compute_engine, impersonated_credentials
from google.auth.credentials import AnonymousCredentials, Credentials
from google.auth.transport.requests import Request
from google.cloud.firestore_v1 import AsyncClient

from app.core.config import Settings
from app.database.target import validate_target

SCOPES = ["https://www.googleapis.com/auth/datastore"]


def _reader_credentials(settings: Settings) -> Credentials:
    account = settings.firestore_reader_service_account
    if settings.firestore_auth_mode == "impersonation":
        source, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        reader: Credentials = impersonated_credentials.Credentials(  # type: ignore[no-untyped-call]
            source_credentials=source, target_principal=account, target_scopes=SCOPES, lifetime=1800
        )
    elif settings.firestore_auth_mode == "attached":
        reader = compute_engine.Credentials(scopes=SCOPES)  # type: ignore[no-untyped-call]
    else:
        raise RuntimeError("Cloud credentials requested in emulator mode")
    reader.refresh(Request())  # type: ignore[no-untyped-call]
    if getattr(reader, "service_account_email", None) != account:
        raise RuntimeError("Unexpected reader identity")
    return reader


@asynccontextmanager
async def firestore_client(settings: Settings) -> AsyncIterator[AsyncClient]:
    # The SDK reads this process variable, not Pydantic's dotenv file.
    validate_target(settings)
    previous = os.environ.get("FIRESTORE_EMULATOR_HOST")
    emulator = settings.firestore_auth_mode == "emulator"
    credentials: Credentials
    if emulator:
        credentials = AnonymousCredentials()  # type: ignore[no-untyped-call]
        os.environ["FIRESTORE_EMULATOR_HOST"] = settings.firestore_emulator_host
    else:
        try:
            async with asyncio.timeout(20):
                credentials = await asyncio.to_thread(_reader_credentials, settings)
        except Exception:
            # Authentication providers can include sensitive response bodies in exceptions.
            raise RuntimeError("Firestore reader authentication failed") from None
        # An explicitly empty environment variable can still trigger SDK emulator detection.
        os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
    try:
        client = AsyncClient(
            project=settings.firebase_project_id,
            database=settings.firestore_database_id,
            credentials=credentials,
        )
        try:
            yield client
        finally:
            # Explicitly close the async gRPC channel. BaseClient.close handles HTTP only.
            await client._firestore_api.transport.close()
    finally:
        if previous is None:
            os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
        else:
            os.environ["FIRESTORE_EMULATOR_HOST"] = previous
