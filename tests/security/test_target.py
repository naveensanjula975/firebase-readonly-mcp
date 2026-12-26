import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.database.target import validate_target

CLOUD = {
    "app_env": "production",
    "auth_mode": "oauth",
    "firebase_project_id": "reports-only",
    "expected_project_id": "reports-only",
    "firestore_auth_mode": "attached",
    "firestore_reader_service_account": "report-reader@reports-only.iam.gserviceaccount.com",
    "firestore_emulator_host": "",
}
LOCAL = {
    "app_env": "development",
    "auth_mode": "bearer",
    "firebase_project_id": "demo-firebase-mcp",
    "expected_project_id": "",
    "firestore_auth_mode": "emulator",
    "firestore_reader_service_account": "",
    "firestore_emulator_host": "127.0.0.1:8080",
}


@patch.dict(os.environ, {}, clear=True)
class TargetChecks(unittest.TestCase):
    def test_explicit_cloud_targets(self):
        validate_target(SimpleNamespace(**CLOUD))
        validate_target(SimpleNamespace(**(CLOUD | {
            "app_env": "staging", "firestore_auth_mode": "impersonation",
        })))
        for changes in (
            {"app_env": "development"}, {"firebase_project_id": "wrong-project"},
            {"expected_project_id": ""}, {"firestore_reader_service_account": ""},
            {"auth_mode": "bearer"}, {"firestore_auth_mode": "default"},
            {"firestore_emulator_host": "localhost:8080"},
            {"firebase_project_id": "demo-test", "expected_project_id": "demo-test"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_target(SimpleNamespace(**(CLOUD | changes)))

    def test_no_ambient_cloud_overrides(self):
        for name in ("GOOGLE_APPLICATION_CREDENTIALS", "FIRESTORE_EMULATOR_HOST"):
            with patch.dict(os.environ, {name: "set"}), self.assertRaises(ValueError):
                validate_target(SimpleNamespace(**CLOUD))

    def test_emulator_target_restrictions(self):
        validate_target(SimpleNamespace(**LOCAL))
        for changes in (
            {"app_env": "production"}, {"firebase_project_id": "reports-only"},
            {"firestore_emulator_host": "example.org:8080"},
            {"firestore_emulator_host": "127.0.0.1:65536"},
            {"firestore_reader_service_account": CLOUD["firestore_reader_service_account"]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_target(SimpleNamespace(**(LOCAL | changes)))

    def test_cloud_run_requires_attached_account(self):
        os.environ["K_SERVICE"] = "reader"
        validate_target(SimpleNamespace(**CLOUD))
        for target in (LOCAL, CLOUD | {"firestore_auth_mode": "impersonation"}):
            with self.assertRaisesRegex(ValueError, "attached reader"):
                validate_target(SimpleNamespace(**target))
