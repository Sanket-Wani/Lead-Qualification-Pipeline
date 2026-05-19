from copy import deepcopy
from datetime import UTC, datetime
from uuid import UUID

import httpx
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
                stage="notify",
                status=status,
                payload=_snapshot(state),
                error_message=error_message,
            )
        )


async def notify_node(state: LeadState) -> LeadState:
    if state["failed"]:
        return state

    if not state["final_classification"]:
        logger.critical(f"Notify node received no terminal classification for lead {state['lead_id']}; defaulting to COLD")
        state["final_classification"] = "COLD"

    await _event(state, "STARTED")

    payload = {
        "lead_id": state["lead_id"],
        "classification": state["final_classification"],
        "score": state["score"],
        "confidence": state["confidence"],
        "extracted": state["extracted"],
        "routing_reason": state["reasoning"],
        "overrides": state["overrides"],
        "processed_at": datetime.now(UTC).isoformat(),
    }

    error_message: str | None = None
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(settings.MOCK_CRM_INTERNAL_URL, json=payload)
            if response.status_code != 200:
                error_message = f"mock CRM returned HTTP {response.status_code}: {response.text[:300]}"
                logger.warning(f"CRM notification failed for lead {state['lead_id']}: {error_message}")
    except httpx.HTTPError as exc:
        error_message = str(exc)
        logger.warning(f"CRM notification failed for lead {state['lead_id']}: {exc}")

    async with get_session() as session:
        await session.execute(
            update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="NOTIFIED")
        )

    await _event(state, "COMPLETED", error_message)
    return state
