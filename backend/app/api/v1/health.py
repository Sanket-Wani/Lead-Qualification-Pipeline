from datetime import UTC, datetime

import redis.asyncio as redis
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import settings
from app.core.database import get_session
from app.schemas.base import response_envelope


router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request):
    postgres_status = "ok"
    redis_status = "ok"

    try:
        try:
            async with get_session() as session:
                await session.execute(text("SELECT 1"))
        except Exception as exc:
            postgres_status = f"error: {exc}"

        try:
            client = redis.from_url(settings.REDIS_URL, decode_responses=True)
            try:
                await client.ping()
            finally:
                await client.aclose()
        except Exception as exc:
            redis_status = f"error: {exc}"

        dependency_ok = postgres_status == "ok" and redis_status == "ok"
        return JSONResponse(
            status_code=200,
            content=response_envelope(
                success=True,
                data={
                    "status": "healthy" if dependency_ok else "degraded",
                    "postgres": postgres_status,
                    "redis": redis_status,
                    "timestamp": datetime.now(UTC).isoformat(),
                },
                request=request,
            ),
        )
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content=response_envelope(
                success=False,
                data={
                    "status": "degraded",
                    "postgres": postgres_status,
                    "redis": redis_status,
                    "timestamp": datetime.now(UTC).isoformat(),
                },
                error=f"Health check failed: {exc}",
                request=request,
            ),
        )
