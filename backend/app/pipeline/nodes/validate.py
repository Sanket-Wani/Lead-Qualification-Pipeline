import re
from copy import deepcopy
from uuid import UUID

from sqlalchemy import update

from app.core.database import get_session
from app.models.lead import Lead, PipelineEvent
from app.pipeline.state import LeadState


CONTACT_PATTERN = re.compile(r"(^[^@\s]+@[^@\s]+\.[^@\s]+$)|(^\+?[0-9][0-9\s().-]{6,}$)")


def _snapshot(state: LeadState) -> dict:
    return deepcopy(dict(state))


async def _event(state: LeadState, status: str, error_message: str | None = None) -> None:
    async with get_session() as session:
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="validate",
                status=status,
                payload=_snapshot(state),
                error_message=error_message,
            )
        )


async def validate_node(state: LeadState) -> LeadState:
    async with get_session() as session:
        await session.execute(
            update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="VALIDATING")
        )
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="validate",
                status="STARTED",
                payload=_snapshot(state),
            )
        )

    errors: list[str] = []
    if not isinstance(state.get("name"), str) or not state["name"].strip():
        errors.append("name must be a non-empty string")
    if not isinstance(state.get("contact"), str) or not CONTACT_PATTERN.match(state["contact"].strip()):
        errors.append("contact must be a valid email address or phone number")
    if not isinstance(state.get("raw_message"), str) or len(state["raw_message"].strip()) < 10:
        errors.append("raw_message must be at least 10 characters")

    state["validation_errors"] = errors
    state["validation_passed"] = not errors
    if errors:
        state["failed"] = True
        state["error"] = "; ".join(errors)
        async with get_session() as session:
            await session.execute(
                update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="FAILED")
            )
        await _event(state, "FAILED", state["error"])
    else:
        await _event(state, "COMPLETED")

    return state
