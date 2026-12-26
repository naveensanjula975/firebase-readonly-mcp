from __future__ import annotations

import time

import structlog
from starlette.types import Scope

from app.middleware.request_id import AuditContext


def audit(context: AuditContext, scope: Scope, status: int, start: float) -> None:
    route = scope.get("route")
    structlog.get_logger().info(
        "access",
        request_id=context.request_id,
        actor=context.client[:16] or "anonymous",
        action=context.action if context.action != "request" else getattr(route, "name", "request"),
        status=status,
        outcome=context.result or ("success" if status < 400 else "rejected"),
        elapsed_ms=round((time.monotonic() - start) * 1000, 2),
    )
