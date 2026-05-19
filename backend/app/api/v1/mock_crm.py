from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.lead import CrmNotification
from app.schemas.base import response_envelope


router = APIRouter(prefix="/mock-crm", tags=["mock-crm"])


@router.post("/ingest")
async def ingest_notification(request: Request, db: AsyncSession = Depends(get_db)):
    payload = await request.json()
    notification = CrmNotification(
        lead_id=str(payload.get("lead_id", "")),
        payload=payload,
    )
    db.add(notification)
    await db.commit()
    await db.refresh(notification)
    return JSONResponse(
        status_code=200,
        content=response_envelope(
            success=True,
            data={"received": True, "notification_id": str(notification.id)},
            request=request,
        ),
    )


@router.get("/notifications")
async def list_notifications(request: Request, db: AsyncSession = Depends(get_db)):
    notifications = await db.scalars(
        select(CrmNotification).order_by(CrmNotification.received_at.desc()).limit(50)
    )
    return response_envelope(
        success=True,
        data=[
            {
                "id": str(notification.id),
                "lead_id": notification.lead_id,
                "payload": notification.payload,
                "received_at": notification.received_at.isoformat() if notification.received_at else None,
            }
            for notification in notifications.all()
        ],
        request=request,
    )
