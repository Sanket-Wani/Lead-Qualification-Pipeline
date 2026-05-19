from copy import deepcopy
from uuid import UUID

import instructor
from loguru import logger
from openai import AsyncOpenAI, OpenAIError
from sqlalchemy import update

from app.core.config import settings
from app.core.database import get_session
from app.models.lead import Lead, PipelineEvent
from app.pipeline.state import LeadState
from app.schemas.ai_outputs import ExtractedLead

try:
    from instructor.exceptions import InstructorRetryException
except ImportError:
    InstructorRetryException = Exception


EXTRACT_SYSTEM_PROMPT = """You are a lead data extraction specialist for a B2B sales platform.
You receive raw, unstructured messages from inbound leads and extract structured data.

Rules:
- Extract only what is explicitly stated or strongly implied. Do not fabricate.
- budget_signal: True only if the message contains any reference to budget, price, cost, investment, or money.
- urgency_signal: True only if the message contains any reference to timeline, deadline, ASAP, or explicit timeframe.
- company_size: return null if not inferable.
- intent: one sentence, present tense, third person. Example: "The lead wants to automate their sales outreach pipeline."
- pain_points: direct quotes or close paraphrases of stated problems, not inferences.
"""


client = instructor.from_openai(
    AsyncOpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_BASE_URL)
)


def _snapshot(state: LeadState) -> dict:
    return deepcopy(dict(state))


async def _event(state: LeadState, status: str, error_message: str | None = None) -> None:
    async with get_session() as session:
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="extract",
                status=status,
                payload=_snapshot(state),
                error_message=error_message,
            )
        )


async def extract_node(state: LeadState) -> LeadState:
    if state["failed"]:
        return state

    async with get_session() as session:
        await session.execute(
            update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="EXTRACTING")
        )
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="extract",
                status="STARTED",
                payload=_snapshot(state),
            )
        )

    user_message = (
        f"Lead name: {state['name']}\n"
        f"Source: {state['source']}\n"
        f"Message:\n{state['raw_message']}"
    )

    try:
        result = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_model=ExtractedLead,
            max_retries=3,
            messages=[
                {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )
        state["extracted"] = result.model_dump()
        await _event(state, "COMPLETED")
    except (InstructorRetryException, OpenAIError, Exception) as exc:
        state["failed"] = True
        state["error"] = str(exc)
        logger.error(f"Extract node failed for lead {state['lead_id']}: {exc}")
        async with get_session() as session:
            await session.execute(
                update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="FAILED")
            )
        await _event(state, "FAILED", str(exc))

    return state
