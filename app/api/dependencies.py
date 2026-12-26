from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services import Services


# Advertise the bearer scheme in OpenAPI. The outer ASGI boundary already enforced it.
bearer = HTTPBearer(auto_error=False)


def services(
    request: Request, _auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Services:
    result: Services = request.app.state.services
    return result


ServiceDependency = Annotated[Services, Depends(services)]
