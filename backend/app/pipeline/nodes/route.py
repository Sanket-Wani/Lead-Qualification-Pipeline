from copy import deepcopy
from uuid import UUID

from loguru import logger
from sqlalchemy import update

from app.core.config import settings
from app.core.database import get_session
from app.models.lead import Lead, PipelineEvent
from app.pipeline.state import LeadState


def _snapshot(state: LeadState) -> dict:
    return deepcopy(dict(state))


async def _event(state: LeadState, status: str, error_message: str | None = None) -> None:
    async with get_session() as session:
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="route",
                status=status,
                payload=_snapshot(state),
                error_message=error_message,
            )
        )


async def route_node(state: LeadState) -> LeadState:
    if state["failed"]:
        return state

    async with get_session() as session:
        await session.execute(
            update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="ROUTING")
        )
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="route",
                status="STARTED",
                payload=_snapshot(state),
            )
        )

    extracted = state["extracted"] or {}
    intent_tag = state["intent_tag"]
    score = state["score"] if state["score"] is not None else 0.0

    if extracted.get("budget_signal") is False and intent_tag == "HOT":
        intent_tag = "WARM"
        state["intent_tag"] = "WARM"
        state["overrides"].append("guardrail_override: budget_signal_missing")
        logger.warning(f"Guardrail triggered for lead {state['lead_id']}: budget_signal_missing")

    if score >= settings.HOT_THRESHOLD and intent_tag == "HOT":
        classification = "HOT"
    elif score >= settings.WARM_THRESHOLD:
        classification = "WARM"
    else:
        classification = "COLD"

    if classification is None:
        logger.critical(f"Route node produced no classification for lead {state['lead_id']}; defaulting to COLD")
        classification = "COLD"

    state["final_classification"] = classification

    async with get_session() as session:
        await session.execute(
            update(Lead)
            .where(Lead.id == UUID(state["lead_id"]))
            .values(classification=classification, score=score)
        )

    await _event(state, "COMPLETED")
    return state
