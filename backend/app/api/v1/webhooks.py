import json
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import verify_webhook_signature
from app.models.lead import Lead
from app.schemas.base import response_envelope
from app.schemas.webhook import WebhookPayload
from app.workers.processor import process_lead


router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _lead_data(lead: Lead) -> dict:
    return {
        "id": str(lead.id),
        "name": lead.name,
        "contact": lead.contact,
        "source": lead.source,
        "status": lead.status,
        "classification": lead.classification,
        "score": lead.score,
        "created_at": lead.created_at.isoformat() if lead.created_at else None,
    }


def _initial_state(lead_id: UUID, payload: WebhookPayload) -> dict:
    return {
        "lead_id": str(lead_id),
        "raw_message": payload.raw_data.message,
        "name": payload.raw_data.name,
        "contact": payload.raw_data.contact,
        "source": payload.source,
        "metadata": payload.raw_data.metadata,
        "validation_passed": False,
        "validation_errors": [],
        "extracted": None,
        "score": None,
        "confidence": None,
        "intent_tag": None,
        "reasoning": None,
        "final_classification": None,
        "overrides": [],
        "error": None,
        "failed": False,
    }


@router.post("/lead")
async def receive_lead_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_webhook_signature: str | None = Header(default=None, alias="X-Webhook-Signature"),
    db: AsyncSession = Depends(get_db),
):
    body = await request.body()
    if not verify_webhook_signature(body, x_webhook_signature):
        return JSONResponse(
            status_code=401,
            content=response_envelope(
                success=False,
                error="Invalid or missing webhook signature",
                request=request,
            ),
        )

    try:
        payload = WebhookPayload.model_validate(json.loads(body.decode("utf-8")))
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError) as exc:
        return JSONResponse(
            status_code=422,
            content=response_envelope(success=False, error=f"Invalid webhook payload: {exc}", request=request),
        )

    existing = await db.scalar(select(Lead).where(Lead.idempotency_key == payload.idempotency_key))
    if existing:
        return JSONResponse(
            status_code=200,
            content=response_envelope(success=True, data=_lead_data(existing), request=request),
        )

    lead = Lead(
        idempotency_key=payload.idempotency_key,
        source=payload.source,
        raw_message=payload.raw_data.message,
        name=payload.raw_data.name,
        contact=payload.raw_data.contact,
        metadata_json=payload.raw_data.metadata,
        status="RECEIVED",
    )
    db.add(lead)
    await db.commit()
    await db.refresh(lead)

    initial_state = _initial_state(lead.id, payload)
    background_tasks.add_task(process_lead, str(lead.id), initial_state)

    return JSONResponse(
        status_code=202,
        content=response_envelope(
            success=True,
            data={"lead_id": str(lead.id), "status": "queued"},
            request=request,
        ),
    )
