from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1 import health, leads, mock_crm, pipeline, webhooks
from app.core.database import create_tables
from app.core.logging import configure_logging
from app.schemas.base import response_envelope


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    await create_tables()
    logger.info("AI Lead Qualification & Routing Engine v1.0 started")
    yield
    logger.info("AI Lead Qualification & Routing Engine shutdown")


app = FastAPI(title="AI Lead Qualification & Routing Engine", version="1.0", lifespan=lifespan)

app.add_middleware(RequestIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=response_envelope(success=False, error=str(exc), request=request),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=response_envelope(success=False, error=str(exc.detail), request=request),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(f"Unhandled API exception: {exc}")
    return JSONResponse(
        status_code=500,
        content=response_envelope(success=False, error="Internal server error", request=request),
    )


app.include_router(health.router)
app.include_router(webhooks.router, prefix="/api/v1")
app.include_router(leads.router, prefix="/api/v1")
app.include_router(mock_crm.router, prefix="/api/v1")
app.include_router(pipeline.router, prefix="/api/v1")
