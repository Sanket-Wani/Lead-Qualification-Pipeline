from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RawLeadData(BaseModel):
    model_config = ConfigDict(strict=True)

    name: str
    contact: str
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebhookPayload(BaseModel):
    model_config = ConfigDict(strict=True)

    idempotency_key: str
    source: Literal["typeform", "facebook_lead", "manual", "api"]
    raw_data: RawLeadData
