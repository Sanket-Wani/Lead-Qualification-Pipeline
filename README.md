# AI Lead Qualification & Routing Engine

Async, event-driven lead qualification pipeline using LangGraph, FastAPI, and deterministic AI guardrails.

## Architecture Diagram

```text
[External Caller]
      |
      v
POST /api/v1/webhooks/lead   <- HMAC signature validated
      |
  +---v------------------------------+
  | 1. Parse + validate payload      |
  | 2. Check idempotency key in DB   |
  | 3. Persist lead (status=RECEIVED)|
  | 4. Launch BackgroundTask         |
  | 5. Return 202 + lead_id          |
  +----------------------------------+
                |
                v (async - caller is gone)
    [FastAPI BackgroundTask]
                |
                v
     +----------------------+
     |   LangGraph Pipeline |
     |                      |
     |  [validate_node]     |
     |       |              |
     |  [extract_node]      |
     |       |              |
     |  [qualify_node]      |
     |       |              |
     |  [route_node]        |
     |       |              |
     |  [notify_node]       |
     +----------------------+
                |
                v
  [PostgreSQL - pipeline_events table]
                |
                v
  [GET /leads/{id} polling by frontend]
```

## Pipeline Stages Table

| Stage | Type | Responsibility |
|---|---|---|
| validate | Deterministic | Field presence, format validation |
| extract | AI (instructor) | Structured extraction from unstructured text |
| qualify | AI (instructor) | BANT score + intent classification |
| route | Deterministic | Guardrail override + final label assignment |
| notify | Deterministic | CRM webhook dispatch |

## Tech Stack Table

| Layer | Technology |
|---|---|
| Runtime | Python 3.11+ |
| API | FastAPI |
| Async processing | FastAPI BackgroundTasks |
| Orchestration | LangGraph |
| Structured AI | OpenAI + instructor + Pydantic v2 |
| Database | PostgreSQL + SQLAlchemy 2.0 async + asyncpg |
| Redis | redis-py async health dependency |
| Logging | loguru with correlation IDs |
| Frontend | Single HTML file, Tailwind CDN, vanilla JS polling |

## API Reference

All responses use:

```json
{"success": true, "data": {}, "error": null, "request_id": "uuid"}
```

### `GET /health`

Returns dependency status for Postgres and Redis.

```json
{"success": true, "data": {"status": "healthy", "postgres": "ok", "redis": "ok", "timestamp": "2026-05-19T00:00:00+00:00"}, "error": null, "request_id": "uuid"}
```

### `POST /api/v1/webhooks/lead`

Headers:

```text
X-Webhook-Signature: sha256=<hmac hex digest>
```

Request:

```json
{
  "idempotency_key": "7b9a0b5b-29d3-4b3b-92cc-dbd28ac2d3c9",
  "source": "typeform",
  "raw_data": {
    "name": "Avery Johnson",
    "contact": "avery@example.com",
    "message": "We need lead routing live in two weeks and have budget approved.",
    "metadata": {"campaign": "demo"}
  }
}
```

Response `202`:

```json
{"success": true, "data": {"lead_id": "uuid", "status": "queued"}, "error": null, "request_id": "uuid"}
```

Duplicate idempotency keys return `200` with the existing lead state and do not reprocess.

### `GET /api/v1/leads`

Returns the latest 50 leads.

### `GET /api/v1/leads/{lead_id}`

Returns one lead and ordered `pipeline_events` audit history.

### `POST /api/v1/leads/{lead_id}/retry`

Retries a `FAILED` lead. Non-failed leads return `409`.

### `POST /api/v1/mock-crm/ingest`

Internal CRM receiver used by `notify_node`.

### `GET /api/v1/mock-crm/notifications`

Returns CRM notifications ordered newest first.

### `GET /api/v1/pipeline/stats`

Response:

```json
{
  "success": true,
  "data": {
    "total": 10,
    "by_status": {"RECEIVED": 0, "VALIDATING": 0, "EXTRACTING": 0, "QUALIFYING": 0, "ROUTING": 0, "NOTIFIED": 9, "FAILED": 1},
    "by_classification": {"HOT": 3, "WARM": 4, "COLD": 2, "unclassified": 1},
    "avg_score": 62.4
  },
  "error": null,
  "request_id": "uuid"
}
```

## Local Setup

```bash
cp .env.example .env
# Populate OPENAI_API_KEY and WEBHOOK_SECRET
docker-compose up
```

Open `frontend/index.html` in a browser after the API is running.

## Environment Variables Table

| Variable | Description | Source |
|---|---|---|
| `DATABASE_URL` | Async PostgreSQL connection URL | Local Docker Compose or Railway Postgres |
| `REDIS_URL` | Redis connection URL | Local Docker Compose or Railway Redis |
| `OPENAI_API_KEY` | API key for structured extraction and qualification | platform.openai.com/api-keys |
| `OPENAI_MODEL` | OpenAI model used by instructor | Default `gpt-4o` |
| `OPENAI_BASE_URL` | Optional OpenAI-compatible endpoint for non-OpenAI providers | Gemini AI Studio uses `https://generativelanguage.googleapis.com/v1beta/openai/` |
| `WEBHOOK_SECRET` | HMAC signing secret | Generate with Python `secrets.token_hex(32)` |
| `HOT_THRESHOLD` | Deterministic hot score threshold | Application config |
| `WARM_THRESHOLD` | Deterministic warm score threshold | Application config |
| `MOCK_CRM_INTERNAL_URL` | Internal URL for notification dispatch | Local API URL |

## Design Decisions

1. **Webhook returns `202`, not `200`**: ingestion is decoupled from processing, so callers receive acceptance once persistence and enqueueing succeed.
2. **BackgroundTasks instead of ARQ**: keeps the demo self-contained; production should move processing into a separate worker.
3. **Guardrail node separation**: AI extracts and scores only; deterministic routing owns final business decisions and overrides.
4. **Append-only events**: `pipeline_events` is the audit log of record, while `leads.status` is a read model.
5. **Idempotency key**: duplicate external submissions return the existing state and avoid repeated AI calls or CRM notifications.

## Production Gaps

This demo intentionally omits Alembic migrations, a separate ARQ or Celery worker, auth middleware, rate limiting, and multi-tenant isolation. A production version would add migration discipline, durable queues, retry policies, dead-letter handling, signed service-to-service CRM calls, tenant-scoped records, and observability with traces and metrics. CORS currently allows all origins for demo convenience only.

## What I'd Build Next

- Async retry UI for `FAILED` leads
- Dead-letter queue semantics
- Slack notification node
- Campaign-level pipeline config
