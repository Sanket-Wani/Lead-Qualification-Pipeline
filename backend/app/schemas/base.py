from typing import Any

from fastapi import Request
from pydantic import BaseModel, ConfigDict


class Envelope(BaseModel):
    model_config = ConfigDict(strict=True)

    success: bool
    data: Any
    error: str | None
    request_id: str


def get_request_id(request: Request | None = None, request_id: str | None = None) -> str:
    if request_id:
        return request_id
    if request is not None:
        return getattr(request.state, "request_id", "")
    return ""


def response_envelope(
    *,
    success: bool,
    data: Any = None,
    error: str | None = None,
    request: Request | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    return {
        "success": success,
        "data": data,
        "error": error,
        "request_id": get_request_id(request, request_id),
    }
