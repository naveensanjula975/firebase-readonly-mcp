from fastapi import APIRouter

from app.api.dependencies import ServiceDependency
from app.schemas.response import Status

router = APIRouter()


@router.get("/health")
async def health() -> Status:
    return Status(status="ok")


@router.get("/ready")
async def ready(services: ServiceDependency) -> Status:
    await services.queries.reader.ready(next(iter(services.collections.policies)))
    return Status(status="ready")
