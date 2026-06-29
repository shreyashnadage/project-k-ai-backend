# Authentication

The API supports two authentication methods: API keys and JWT tokens.

## Development Mode

When no API keys are configured (`API_KEYS` env var is empty), all endpoints are accessible without authentication. The auth middleware returns `"dev-no-auth"` as the identity.

## API Key Authentication

Pass the API key in the `X-API-Key` header:

```bash
curl -X POST http://localhost:8100/v1/sessions \
  -H "X-API-Key: your-api-key-here" \
  -H "Content-Type: application/json" \
  -d '{"workflow_id": "loan_consultation"}'
```

Configure API keys via the `API_KEYS` environment variable (comma-separated list):

```env
API_KEYS=key1,key2,key3
```

API keys are intended for service-to-service communication (e.g., WhatsApp webhook adapter, backend service).

## JWT Authentication

Pass a JWT token in the `Authorization: Bearer` header:

```bash
curl -X POST http://localhost:8100/v1/sessions \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIs..." \
  -H "Content-Type: application/json" \
  -d '{"workflow_id": "loan_consultation"}'
```

JWT tokens are verified against the `JWT_SECRET` environment variable using HS256. The `sub` claim is used as the user identity.

This is intended for platform app users authenticated via Supabase.

## Auth Precedence

1. If `X-API-Key` is present and valid → authenticated
2. If `Authorization: Bearer` is present and valid → authenticated
3. If neither is present and no keys/secrets are configured → dev mode pass-through
4. Otherwise → 401 Unauthorized

## Endpoint Auth Requirements

| Endpoint | Auth Required |
|----------|--------------|
| `GET /health` | No |
| `GET /ready` | No |
| `POST /v1/sessions` | Yes |
| `GET /v1/sessions/{id}` | Yes |
| `POST /v1/chat/send` | Yes |
