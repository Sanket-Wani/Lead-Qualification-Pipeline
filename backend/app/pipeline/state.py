from typing import Literal, TypedDict


class LeadState(TypedDict):
    lead_id: str
    raw_message: str
    name: str
    contact: str
    source: str
    metadata: dict
    validation_passed: bool
    validation_errors: list[str]
    extracted: dict | None
    score: float | None
    confidence: float | None
    intent_tag: str | None
    reasoning: str | None
    final_classification: Literal["HOT", "WARM", "COLD"] | None
    overrides: list[str]
    error: str | None
    failed: bool
