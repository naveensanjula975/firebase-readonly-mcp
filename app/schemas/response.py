from pydantic import BaseModel


class ErrorResponse(BaseModel):
    error: str
    request_id: str


class Status(BaseModel):
    status: str
