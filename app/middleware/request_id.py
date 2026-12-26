from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import uuid4

from app.core.exceptions import ServiceError


@dataclass
class AuditContext:
    request_id: str = field(default_factory=lambda: uuid4().hex)
    client: str = ""
    action: str = "request"
    result: str = ""


current: ContextVar[AuditContext] = ContextVar("audit_context")


def principal() -> str:
    client = current.get().client
    if not client:
        raise ServiceError(401, "invalid_token")
    return client
