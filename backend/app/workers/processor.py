from uuid import UUID

from loguru import logger
from sqlalchemy import update

from app.core.database import get_session
from app.core.logging import set_correlation_id
from app.models.lead import Lead
from app.pipeline.graph import pipeline


async def process_lead(lead_id: str, initial_state: dict) -> None:
    set_correlation_id(lead_id)
    logger.info(f"Processing started for lead {lead_id}")

    try:
        result = await pipeline.ainvoke(initial_state)
        if result.get("failed"):
            async with get_session() as session:
                await session.execute(update(Lead).where(Lead.id == UUID(lead_id)).values(status="FAILED"))
            logger.error(f"Pipeline completed with failure for lead {lead_id}: {result.get('error')}")
        else:
            logger.info(f"Pipeline completed successfully for lead {lead_id}: {result.get('final_classification')}")
    except Exception as exc:
        logger.error(f"Unhandled exception in pipeline for lead {lead_id}: {exc}")
        async with get_session() as session:
            await session.execute(update(Lead).where(Lead.id == UUID(lead_id)).values(status="FAILED"))
