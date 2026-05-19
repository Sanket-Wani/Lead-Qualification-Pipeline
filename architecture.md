# Architecture

The engine is an async webhook ingestion API plus a LangGraph state machine. The webhook only validates authenticity, persists the received lead, schedules processing, and returns `202 Accepted`.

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

`pipeline_events` is append-only and is the audit log of record. `leads.status` is a read-optimized projection for API and dashboard rendering.
