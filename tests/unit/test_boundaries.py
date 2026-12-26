"""Fast, dependency-free checks. Also collected by pytest."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app.core.exceptions import Forbidden, InvalidQuery, ServiceError
from app.database.protocols import Position, Predicate
from app.policies.field_policy import operators, public_name, valid_id
from app.utils.filters import scalar, validate_filters
from app.utils.pagination import Cursors
from app.utils.serialization import project, serialize


class Boundaries(unittest.TestCase):
    def test_invalid_names(self):
        for name in ("*", "orders/items", "a.b", "password", "apiKey", "credit_card", "access_token", "privateKey", "email", "phone"):
            self.assertFalse(public_name(name))
        self.assertTrue(public_name("created_at"))

    def test_document_ids(self):
        for name in ("../doc", ".", "..", "__name__", "*", "a/b", "%2F", "x" * 129, "", "x\n"):
            self.assertFalse(valid_id(name))
        self.assertTrue(valid_id("p1-v_1.2"))

    def test_project(self):
        fields = {"name": "string", "active": "boolean", "tags": "string[]", "price": "number"}
        raw = {"name": "Tea", "active": False, "tags": ["bag"], "password": "hidden"}
        self.assertEqual(project("p1", raw, fields), {"name": "Tea", "active": False, "tags": ["bag"]})
        with self.assertRaises(ServiceError):
            project("a/b", raw, fields)
        self.assertEqual(serialize(3.5, "number"), 3.5)
        self.assertEqual(serialize(datetime(2025, 1, 1, tzinfo=timezone.utc), "datetime"), "2025-01-01T00:00:00Z")

    def test_bad_values(self):
        for value, kind in [
            (True, "number"), (2**63, "number"), (float("nan"), "number"),
            (float("inf"), "number"), (1, "boolean"), ({"password": "x"}, "string"),
            (["test@example.org"], "string[]"), ("4242 4242 4242 4242", "string"),
            ("Bearer secret", "string"), ("123-45-6789", "string"), ("+1 202 555 0123", "string"), (datetime(2025, 1, 1), "datetime"),
        ]:
            with self.subTest(value=value), self.assertRaises(ServiceError):
                serialize(value, kind)

    def test_unicode_cursor_fits_the_request_schema(self):
        cursors = Cursors("x" * 32, 60)
        position = Position("x" * 128, "🌿" * 256)
        token = cursors.issue(position, ["reader"])
        self.assertLessEqual(len(token), 4096)
        self.assertEqual(cursors.verify(token, ["reader"]), position)

    def test_signed_cursor(self):
        cursors = Cursors("x" * 32, 10)
        position = Position("p1", 10.5)
        binding = ["actor", {"price": 9}]
        with patch("app.utils.pagination.time.time", return_value=100):
            token = cursors.issue(position, binding)
            self.assertEqual(cursors.verify(token, binding), position)
            for invalid, ctx in [(token + "x", binding), ("bad", binding), ("á.b", binding),
                                 (token, ["other"]), (token, ["actor", {"price": 11}])]:
                with self.assertRaises(ServiceError):
                    cursors.verify(invalid, ctx)
        with patch("app.utils.pagination.time.time", return_value=110), self.assertRaises(ServiceError):
            cursors.verify(token, binding)

    def validate(self, *items, order=None):
        fields = {"price": "number", "active": "boolean", "date": "datetime", "tags": "string[]", "category": "string"}
        return validate_filters(
            [Predicate(*item) for item in items], fields,
            {k: operators(v) for k, v in fields.items()}, order,
        )

    def test_dates_and_operators(self):
        values, order = self.validate(
            ("active", "==", True), ("date", ">=", "2026-01-01T05:30:00+05:30"),
            ("date", "<", "2026-02-01T00:00:00Z"),
        )
        self.assertEqual(order, "date")
        self.assertEqual(values[1].value, datetime(2026, 1, 1, tzinfo=timezone.utc))
        for op in ("==", "!=", ">", ">=", "<", "<="):
            self.validate(("price", op, 7))
        self.validate(("price", "in", [1.5, 2]))
        self.validate(("tags", "array-contains", "tea"))

    def test_rejected_filters(self):
        for item in [("unknown", "==", 4), ("price", "like", "x"), ("tags", "in", ["a"])]:
            with self.assertRaises(Forbidden):
                self.validate(item)
        for values in [
            [("price", ">=", 12), ("price", "<=", 7)],
            [("price", ">", 3), ("price", ">=", 4)],
            [("price", "in", 1)], [("price", "==", [1])],
            [("price", "in", [1]), ("tags", "array-contains", "tea")],
            [("price", "!=", 1), ("date", "<=", "2026-01-01T00:00:00Z")],
            [("active", "==", 1)], [("date", "==", "2026-02-30T00:00:00Z")],
        ]:
            with self.subTest(values=values), self.assertRaises(InvalidQuery):
                self.validate(*values)
        with self.assertRaises(InvalidQuery):
            self.validate(("price", ">", 1), order="date")
        for value in ("2026-01-01", "2026-01-01T00:00:00", "2026-01-01T00:00:00+02:75"):
            with self.assertRaises(InvalidQuery):
                scalar("datetime", value)
