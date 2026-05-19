from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExtractedLead(BaseModel):
    """Output schema for extract_node. Returned by AI."""

    model_config = ConfigDict(strict=True)

    intent: str
    pain_points: list[str] = Field(min_length=1, max_length=5)
    budget_signal: bool
    urgency_signal: bool
    company_size: str | None


class QualificationResult(BaseModel):
    """Output schema for qualify_node. Returned by AI."""

    model_config = ConfigDict(strict=True)

    score: float = Field(ge=0.0, le=100.0)
    confidence: float = Field(ge=0.0, le=1.0)
    intent_tag: Literal["HOT", "WARM", "COLD"]
    reasoning: str
