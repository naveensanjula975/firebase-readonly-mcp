from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable
from contextlib import AsyncExitStack, asynccontextmanager
from typing import cast

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

from app.core.config import Settings
from app.core.logging import configure_logging
from app.core.rate_limiter import Limiter, LocalLimiter, RedisLimiter
from app.core.security import Authenticator
from app.database.firebase import firestore_client
from app.database.protocols import Reader
from app.policies.loader import load_policies
from app.repositories.firestore_repository import FirestoreRepository
from app.services import Services
from app.services.collection_service import CollectionService
from app.services.document_service import DocumentService
from app.services.query_service import QueryService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    configure_logging(settings.log_level)
    policies = await asyncio.to_thread(load_policies, settings.collection_policy_path)
    async with AsyncExitStack() as stack:
        reader: Reader | None = app.state.reader
        if reader is None:
            client = await stack.enter_async_context(firestore_client(settings))
            reader = FirestoreRepository(client, settings)
        http = await stack.enter_async_context(httpx.AsyncClient(timeout=5, trust_env=False))
        app.state.auth = Authenticator(settings, http)
        limiter: Limiter = LocalLimiter(settings.rate_limit_per_minute)
        if settings.redis_enabled:
            try:
                redis = Redis.from_url(
                    settings.redis_url.get_secret_value(), socket_connect_timeout=2, socket_timeout=2
                )
                stack.push_async_callback(redis.aclose)
                async with asyncio.timeout(5):
                    await cast(Awaitable[bool], redis.ping())
            except Exception:
                raise RuntimeError("Shared rate limiter startup failed") from None
            limiter = RedisLimiter(redis, settings.rate_limit_per_minute, settings.firebase_project_id)
        app.state.limiter = limiter
        collections = CollectionService(policies)
        queries = QueryService(collections, reader, settings.max_aggregation_rows)
        app.state.services = Services(collections, DocumentService(queries, settings), queries)
        await stack.enter_async_context(app.state.manager.run())
        yield
