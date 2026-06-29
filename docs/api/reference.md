# API Reference

Base URL: `http://localhost:8100` (dev) or your production endpoint.

All endpoints except `/health` and `/ready` require authentication. See [Authentication](authentication.md).

## Health

### `GET /health`

Liveness check. Always returns 200 if the process is running.

**Response:**
```json
{"status": "ok"}
```

### `GET /ready`

Readiness check. Verifies database and Redis connectivity.

**Response (200):**
```json
{
  "status": "ok",
  "checks": {
    "database": "ok",
    "redis": "ok"
  }
}
```

**Response (200, degraded):**
```json
{
  "status": "degraded",
  "checks": {
    "database": "ok",
    "redis": "error: Connection refused"
  }
}
```

## Sessions

### `POST /v1/sessions`

Create a new conversation session.

**Request:**
```json
{
  "workflow_id": "loan_consultation",
  "language": "hi",
  "borrower_id": "client_abc123",
  "channel": "web",
  "channel_user_id": "user@example.com"
}
```

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `workflow_id` | string | no | `"loan_consultation"` | Which workflow to start |
| `language` | string | no | `"hi"` | `hi` or `en` |
| `borrower_id` | string | no | — | Platform client/borrower ID |
| `channel` | string | no | — | `web`, `whatsapp`, `sms` |
| `channel_user_id` | string | no | — | User identifier on that channel |

**Response (200):**
```json
{
  "session_id": "ses_01KWAF830KEP6H2Q2QMKZFZQ8G",
  "greeting": "Namaste! Main aapka loan salahkaar hoon. Bataiye, aapke business mein kya chal raha hai?"
}
```

### `GET /v1/sessions/{session_id}`

Get the current state of a session.

**Response (200):**
```json
{
  "session_id": "ses_01KWAF830KEP6H2Q2QMKZFZQ8G",
  "workflow_id": "loan_consultation",
  "active_phase_id": "understand_need",
  "phase_status": "collecting",
  "total_turn_count": 1,
  "extractions": {
    "funding_trigger": {
      "value": "receivable_delay",
      "confirmed": false,
      "source_turn": 0
    },
    "approximate_amount": {
      "value": 300000,
      "confirmed": false,
      "source_turn": 0
    }
  },
  "workflow_complete": false
}
```

**Response (404):**
```json
{"detail": "Session not found"}
```

## Chat

### `POST /v1/chat/send`

Send a message to an active session and receive the agent's response.

**Request:**
```json
{
  "session_id": "ses_01KWAF830KEP6H2Q2QMKZFZQ8G",
  "message": "Mere customers ne payment nahi diya, 3 lakh pending hai",
  "channel": "web"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `session_id` | string | yes | Session to send to |
| `message` | string | yes | User's message text |
| `channel` | string | no | Channel this message came from |

**Response (200):**
```json
{
  "session_id": "ses_01KWAF830KEP6H2Q2QMKZFZQ8G",
  "response": "Accha, toh main samajh gaya:\n• Zaroorat: customer payments pending\n• Raqam: ₹3,00,000\n• Kab tak: is mahine\n\nKya yeh sahi hai?",
  "phase_id": "understand_need",
  "workflow_complete": false,
  "extractions": {
    "funding_trigger": {"value": "receivable_delay", "confirmed": false, "source_turn": 0},
    "approximate_amount": {"value": 300000, "confirmed": false, "source_turn": 0},
    "urgency_timeline": {"value": "within_month", "confirmed": false, "source_turn": 0}
  }
}
```

**Response (404):** Session not found.

**Response (409):** Session already completed.
```json
{"detail": "Session already completed."}
```

## Response Headers

All responses include:

| Header | Description |
|--------|-------------|
| `X-Request-ID` | Unique request identifier (pass your own via request header or auto-generated) |
| `X-Response-Time-Ms` | Server-side processing time in milliseconds |

## Error Format

All errors follow:

```json
{
  "detail": "Human-readable error message"
}
```

| Status | Meaning |
|--------|---------|
| 401 | Invalid or missing authentication |
| 404 | Session or resource not found |
| 409 | Conflict (e.g., sending to a completed session) |
| 500 | Internal server error |
