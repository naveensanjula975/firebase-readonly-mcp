"""Validate the Firestore destination before any credential or client initialization."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.config import Settings

EMULATOR = re.compile(r"(127\.0\.0\.1|localhost|host\.docker\.internal):([1-9][0-9]{0,4})")
READER = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com")


def validate_target(settings: Settings) -> None:
    mode = settings.firestore_auth_mode
    demo = settings.firebase_project_id.startswith("demo-")
    if os.getenv("K_SERVICE") and mode != "attached":
        raise ValueError("Cloud Run requires the attached reader identity")
    if mode == "emulator":
        address = EMULATOR.fullmatch(settings.firestore_emulator_host)
        if (
            settings.app_env != "development"
            or not demo
            or not address
            or int(address[2]) > 65535
            or settings.firestore_reader_service_account
        ):
            raise ValueError("Use an explicit local emulator and a demo project")
        return
    if (
        mode not in {"attached", "impersonation"}
        or settings.app_env not in {"staging", "production"}
        or settings.auth_mode != "oauth"
        or demo
        or settings.firebase_project_id != settings.expected_project_id
        or settings.firestore_emulator_host
        or os.getenv("FIRESTORE_EMULATOR_HOST")
        or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        or not READER.fullmatch(settings.firestore_reader_service_account)
    ):
        raise ValueError("Cloud requires a pinned project and dedicated reader, without overrides")
