from fastapi import APIRouter

from app.api.v1.endpoints import collections, documents, health

router = APIRouter()
router.include_router(health.router)
router.include_router(collections.router, prefix="/api/v1")
router.include_router(documents.router, prefix="/api/v1")
