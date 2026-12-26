"""Synthetic emulator-only writes. This module is excluded from the runtime image."""
from __future__ import annotations

import os

PROJECT = "demo-firebase-mcp"
ADDRESS = "127.0.0.1:8080"


def check_target() -> None:
    if (
        os.getenv("FIRESTORE_EMULATOR_HOST") != ADDRESS
        or os.getenv("FIREBASE_PROJECT_ID") != PROJECT
        or os.getenv("FIRESTORE_AUTH_MODE", "emulator") != "emulator"
        or os.getenv("APP_ENV", "development") != "development"
    ):
        raise SystemExit("Refusing to seed anything except the loopback demo emulator")


def seed() -> None:
    check_target()
    import httpx

    base = f"http://{ADDRESS}/v1/projects/{PROJECT}/databases/(default)/documents"
    # The emulator recognizes the local owner sentinel even under deny-all client rules.
    with httpx.Client(
        headers={"Authorization": "Bearer owner"}, trust_env=False, follow_redirects=False, timeout=10
    ) as http:
        for i, name in enumerate(("Tea", "Coffee", "Cocoa"), 1):
            created = {"timestampValue": f"2026-01-0{i}T00:00:00Z"}
            fields = {
                "name": {"stringValue": name}, "price": {"integerValue": str(5 if i < 3 else 9)},
                "active": {"booleanValue": i != 2}, "created_at": created,
                "category": {"stringValue": "drinks"},
                "tags": {"arrayValue": {"values": [{"stringValue": "hot"}]}},
                "private_note": {"stringValue": "never_return_this"},
            }
            http.patch(f"{base}/products/p{i}", json={"fields": fields}).raise_for_status()
            order = {
                "status": {"stringValue": "completed" if i < 3 else "pending"},
                "total": {"integerValue": str(i * 10)}, "created_at": created,
            }
            http.patch(f"{base}/orders/o{i}", json={"fields": order}).raise_for_status()


if __name__ == "__main__":
    seed()
