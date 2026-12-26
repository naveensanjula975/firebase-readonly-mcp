import ast
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.exceptions import ServiceError
from app.core.rate_limiter import LocalLimiter
from scripts.seed_emulator import check_target


class StaticChecks(unittest.TestCase):
    def test_runtime_read_surface(self):
        banned = {"batch", "commit", "create", "delete", "add", "set", "update", "transaction",
                  "bulk_writer", "recursive_delete", "collection_group", "offset"}
        for folder in ("app/repositories", "app/database"):
            for path in Path(folder).glob("*.py"):
                tree = ast.parse(path.read_text())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                        self.assertNotIn(node.func.attr, banned, str(path))

    def test_tool_allowlist(self):
        tree = ast.parse(Path("app/mcp/registry.py").read_text())
        handlers = [
            node.args[0].attr for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "tool"
        ]
        self.assertCountEqual(handlers, [
            "list_collections", "describe_collection", "get_document", "list_documents",
            "query_documents", "count_documents", "aggregate_documents",
        ])
        hints = [
            {arg.arg: ast.literal_eval(arg.value) for arg in node.keywords}
            for node in ast.walk(tree) if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute) and node.func.attr == "ToolAnnotations"
        ]
        self.assertEqual(len(hints), 1)
        self.assertTrue(hints[0]["readOnlyHint"])
        self.assertFalse(hints[0]["destructiveHint"])

    def test_emulator_only(self):
        local = {"FIREBASE_PROJECT_ID": "demo-firebase-mcp", "FIRESTORE_EMULATOR_HOST": "127.0.0.1:8080"}
        with patch.dict(os.environ, local, clear=True):
            check_target()
        for bad in [
            {"FIREBASE_PROJECT_ID": "real-project"}, {"FIRESTORE_EMULATOR_HOST": "other:8080"},
            {"APP_ENV": "production"}, {"FIRESTORE_AUTH_MODE": "attached"},
            {"FIRESTORE_EMULATOR_HOST": ""},
        ]:
            with patch.dict(os.environ, local | bad, clear=True), self.assertRaises(SystemExit):
                check_target()


class RateLimits(unittest.IsolatedAsyncioTestCase):
    async def test_limit_isolation_and_reset(self):
        limiter = LocalLimiter(1)
        with patch("app.core.rate_limiter.time.monotonic", return_value=120):
            await limiter.check("a")
            with self.assertRaises(ServiceError) as error:
                await limiter.check("a")
            self.assertEqual(error.exception.status, 429)
            await limiter.check("b")
        with patch("app.core.rate_limiter.time.monotonic", return_value=180):
            await limiter.check("a")
