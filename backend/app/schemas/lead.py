from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


LeadStatus = Literal["RECEIVED", "VALIDATING", "EXTRACTING", "QUALIFYING", "ROUTING", "NOTIFIED", "FAILED"]
Classification = Literal["HOT", "WARM", "COLD"]
EventStatus = Literal["STARTED", "COMPLETED", "FAILED"]


class LeadSummary(BaseModel):
    model_config = ConfigDict(strict=True)

    id: UUID
    name: str
    contact: str
    source: str
    status: LeadStatus
    classification: Classification | None
    score: float | None
    created_at: datetime


class PipelineEventResponse(BaseModel):
    model_config = ConfigDict(strict=True)

    id: UUID
    lead_id: UUID
    stage: str
    status: EventStatus
    payload: dict[str, Any]
    error_message: str | None
    created_at: datetime


class LeadDetail(LeadSummary):
    raw_message: str
    metadata: dict[str, Any]
    updated_at: datetime
    events: list[PipelineEventResponse]
