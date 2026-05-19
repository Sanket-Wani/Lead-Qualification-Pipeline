from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.lead import Lead
from app.schemas.base import response_envelope


router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.get("/stats")
async def pipeline_stats(request: Request, db: AsyncSession = Depends(get_db)):
    total = await db.scalar(select(func.count(Lead.id)))

    status_rows = await db.execute(select(Lead.status, func.count(Lead.id)).group_by(Lead.status))
    by_status = {
        "RECEIVED": 0,
        "VALIDATING": 0,
        "EXTRACTING": 0,
        "QUALIFYING": 0,
        "ROUTING": 0,
        "NOTIFIED": 0,
        "FAILED": 0,
    }
    by_status.update({status: count for status, count in status_rows.all()})

    classification_rows = await db.execute(select(Lead.classification, func.count(Lead.id)).group_by(Lead.classification))
    by_classification = {"HOT": 0, "WARM": 0, "COLD": 0, "unclassified": 0}
    by_classification.update(
        {classification if classification is not None else "unclassified": count for classification, count in classification_rows.all()}
    )

    avg_score = await db.scalar(select(func.avg(Lead.score)).where(Lead.score.is_not(None)))

    return response_envelope(
        success=True,
        data={
            "total": int(total or 0),
            "by_status": by_status,
            "by_classification": by_classification,
            "avg_score": float(avg_score) if avg_score is not None else None,
        },
        request=request,
    )
