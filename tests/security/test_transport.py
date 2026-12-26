"""Network and ASGI limits that can run without a server or external services."""

import asyncio
import unittest
from unittest.mock import AsyncMock

from app.core.exceptions import Forbidden, ServiceError
from app.core.network import check_authority, hostname, validate_proxies, web_url
from app.middleware.body import bounded_receive, content_length


class NetworkValidation(unittest.TestCase):
    def test_trusted_proxies(self):
        for good in ("", "127.0.0.1", "10.0.0.0/24,::1"):
            validate_proxies(good)
        for bad in ("*", "0.0.0.0/0", "::/0", "localhost", "10.0.0.5/24", "127.0.0.1,"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                validate_proxies(bad)

    def test_endpoints(self):
        self.assertTrue(web_url("https://identity.example.org:443/keys"))
        self.assertTrue(web_url("http://localhost:8000", origin=True, https_only=False))
        self.assertFalse(web_url("https://example.org/path", origin=True))
        for value in (
            "http://identity.example.org", "https://bad..host", "https://@host",
            "https://host:65536", "https://host:bad", "https://user:secret@host",
            "https://example.org #", "https://[", "https://host\\@example.org",
            "https://example.org?token=x", "https://example.org/#fragment",
        ):
            self.assertFalse(web_url(value), value)
        for name in ("", "*", "a.", "-bad", "host:8000", "a" * 64):
            self.assertFalse(hostname(name))

    def test_host_and_origin(self):
        check_authority("LOCALHOST:8000", None, ["localhost"], [])
        check_authority("reports.example", "https://app.example", ["reports.example"], ["https://app.example"])
        with self.assertRaises(Forbidden):
            check_authority("localhost", "null", ["localhost"], [])
        for host in ("", "host:0", "host:99999", "host.example", "host:80:80", "host@remote"):
            with self.assertRaisesRegex(ServiceError, "invalid_host"):
                check_authority(host, None, ["host"], [])

    def test_content_length(self):
        self.assertIsNone(content_length(None, 8))
        self.assertEqual(content_length("8", 8), 8)
        for raw in ("-1", "a", "+1", "1,1", "1" * 21):
            with self.assertRaisesRegex(ServiceError, "invalid_content_length"):
                content_length(raw, 8)
        with self.assertRaisesRegex(ServiceError, "request_too_large"):
            content_length("9", 8)


class BodyLimits(unittest.IsolatedAsyncioTestCase):
    async def test_chunks_are_replayed_once(self):
        receive = AsyncMock(side_effect=[
            {"type": "http.request", "body": b"ab", "more_body": True},
            {"type": "http.request", "body": b"cd"},
            {"type": "http.disconnect"},
        ])
        replay = await bounded_receive(receive, 4, 4, 1)
        self.assertEqual(await replay(), {"type": "http.request", "body": b"abcd", "more_body": False})
        self.assertEqual(await replay(), {"type": "http.disconnect"})

    async def test_body_rejections(self):
        for chunks, expected, code in (
            ([{"type": "http.disconnect"}], None, 400),
            ([{"type": "http.request", "body": b"1"}], 2, 400),
            ([{"type": "http.request", "body": b"123", "more_body": True},
              {"type": "http.request", "body": b"45"}], None, 413),
        ):
            with self.assertRaises(ServiceError) as result:
                await bounded_receive(AsyncMock(side_effect=chunks), 4, expected, 1)
            self.assertEqual(result.exception.status, code)

    async def test_stalled_body_is_cancelled(self):
        closed = asyncio.Event()

        async def stalled():
            try:
                await asyncio.Event().wait()
            finally:
                closed.set()

        with self.assertRaisesRegex(ServiceError, "request_timeout") as error:
            await bounded_receive(stalled, 4, None, 0.05)
        self.assertEqual(error.exception.status, 408)
        self.assertTrue(closed.is_set())
