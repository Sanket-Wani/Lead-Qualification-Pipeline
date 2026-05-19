from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.lead import Lead, PipelineEvent
from app.schemas.base import response_envelope
from app.workers.processor import process_lead


router = APIRouter(prefix="/leads", tags=["leads"])


def _summary(lead: Lead) -> dict:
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


def _detail(lead: Lead, events: list[PipelineEvent]) -> dict:
    data = _summary(lead)
    data.update(
        {
            "raw_message": lead.raw_message,
            "metadata": lead.metadata_json,
            "updated_at": lead.updated_at.isoformat() if lead.updated_at else None,
            "events": [
                {
                    "id": str(event.id),
                    "lead_id": str(event.lead_id),
                    "stage": event.stage,
                    "status": event.status,
                    "payload": event.payload,
                    "error_message": event.error_message,
                    "created_at": event.created_at.isoformat() if event.created_at else None,
                }
                for event in events
            ],
        }
    )
    return data


def _initial_state_from_lead(lead: Lead) -> dict:
    return {
        "lead_id": str(lead.id),
        "raw_message": lead.raw_message,
        "name": lead.name,
        "contact": lead.contact,
        "source": lead.source,
        "metadata": lead.metadata_json,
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


@router.get("")
async def list_leads(request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.scalars(select(Lead).order_by(Lead.created_at.desc()).limit(50))
    return response_envelope(success=True, data=[_summary(lead) for lead in result.all()], request=request)


@router.get("/{lead_id}")
async def get_lead(lead_id: UUID, request: Request, db: AsyncSession = Depends(get_db)):
    lead = await db.scalar(select(Lead).options(selectinload(Lead.events)).where(Lead.id == lead_id))
    if not lead:
        return JSONResponse(
            status_code=404,
            content=response_envelope(success=False, error="Lead not found", request=request),
        )

    events = await db.scalars(
        select(PipelineEvent).where(PipelineEvent.lead_id == lead_id).order_by(PipelineEvent.created_at.asc())
    )
    return response_envelope(success=True, data=_detail(lead, events.all()), request=request)


@router.post("/{lead_id}/retry")
async def retry_lead(
    lead_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    lead = await db.scalar(select(Lead).where(Lead.id == lead_id))
    if not lead:
        return JSONResponse(
            status_code=404,
            content=response_envelope(success=False, error="Lead not found", request=request),
        )
    if lead.status != "FAILED":
        return JSONResponse(
            status_code=409,
            content=response_envelope(success=False, error="Only FAILED leads can be retried", request=request),
        )

    await db.execute(
        update(Lead).where(Lead.id == lead_id).values(status="RECEIVED", classification=None, score=None)
    )
    await db.commit()
    await db.refresh(lead)

    background_tasks.add_task(process_lead, str(lead.id), _initial_state_from_lead(lead))
    return JSONResponse(
        status_code=202,
        content=response_envelope(
            success=True,
            data={"lead_id": str(lead.id), "status": "queued"},
            request=request,
        ),
    )
