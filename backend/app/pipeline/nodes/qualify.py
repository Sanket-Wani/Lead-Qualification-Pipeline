import json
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
from app.schemas.ai_outputs import QualificationResult

try:
    from instructor.exceptions import InstructorRetryException
except ImportError:
    InstructorRetryException = Exception


QUALIFY_SYSTEM_PROMPT = """You are an expert B2B sales qualification analyst using BANT methodology (Budget, Authority, Need, Timeline).

Scoring rubric:
- 80-100: HOT - explicit budget signal + clear need + urgency present
- 60-79: HOT - strong need + urgency, budget implied
- 40-59: WARM - clear need, budget or urgency absent
- 20-39: WARM - vague need, minimal signals
- 0-19: COLD - no meaningful buying signals

Set intent_tag based on score ranges above.
Confidence reflects how strongly the available data supports your score. Low confidence = sparse data.
Reasoning: 1-3 sentences, evidence-based. Reference specific signals from the extracted data.
Do not mention this rubric in your reasoning.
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
                stage="qualify",
                status=status,
                payload=_snapshot(state),
                error_message=error_message,
            )
        )


async def qualify_node(state: LeadState) -> LeadState:
    if state["failed"]:
        return state

    async with get_session() as session:
        await session.execute(
            update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="QUALIFYING")
        )
        session.add(
            PipelineEvent(
                lead_id=UUID(state["lead_id"]),
                stage="qualify",
                status="STARTED",
                payload=_snapshot(state),
            )
        )

    user_message = json.dumps(state["extracted"], indent=2, sort_keys=True)

    try:
        result = await client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_model=QualificationResult,
            max_retries=3,
            messages=[
                {"role": "system", "content": QUALIFY_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )
        state["score"] = result.score
        state["confidence"] = result.confidence
        state["intent_tag"] = result.intent_tag
        state["reasoning"] = result.reasoning
        await _event(state, "COMPLETED")
    except (InstructorRetryException, OpenAIError, Exception) as exc:
        state["failed"] = True
        state["error"] = str(exc)
        logger.error(f"Qualify node failed for lead {state['lead_id']}: {exc}")
        async with get_session() as session:
            await session.execute(
                update(Lead).where(Lead.id == UUID(state["lead_id"])).values(status="FAILED")
            )
        await _event(state, "FAILED", str(exc))

    return state
