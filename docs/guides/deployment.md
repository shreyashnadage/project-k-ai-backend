# Deployment Guide

## Environment Variables

All configuration is via environment variables (loaded from `.env` in dev).

### Required

| Variable | Description | Example |
|----------|-------------|---------|
| `SARVAM_API_KEY` | Sarvam AI API key | `sk_...` |

### LLM

| Variable | Default | Description |
|----------|---------|-------------|
| `SARVAM_MODEL` | `sarvam-30b` | Sarvam model ID |

### Database

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://project_k:dev_password@localhost:5432/project_k` | Async PostgreSQL connection string |
| `DB_POOL_SIZE` | `10` | SQLAlchemy connection pool size |
| `DB_MAX_OVERFLOW` | `20` | Max connections beyond pool size |
| `DB_SCHEMA` | `ai` | PostgreSQL schema name |

### Redis

| Variable | Default | Description |
|----------|---------|-------------|
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |

### Authentication

| Variable | Default | Description |
|----------|---------|-------------|
| `JWT_SECRET` | `change-me-in-production` | Secret for JWT verification |
| `API_KEYS` | `[]` | Comma-separated list of valid API keys |

### Observability

| Variable | Default | Description |
|----------|---------|-------------|
| `LANGSMITH_API_KEY` | `""` | LangSmith API key for tracing |
| `LANGSMITH_PROJECT` | `project-k-ai` | LangSmith project name |
| `LANGSMITH_TRACING` | `false` | Enable/disable LangSmith tracing |

### Config

| Variable | Default | Description |
|----------|---------|-------------|
| `CONFIG_DIR` | `config` | Path to JSON config directory |
| `CONFIG_CACHE_TTL_SECONDS` | `30` | Config cache TTL |

### WhatsApp (Phase 4)

| Variable | Default | Description |
|----------|---------|-------------|
| `WHATSAPP_VERIFY_TOKEN` | `""` | Webhook verification token |
| `WHATSAPP_APP_SECRET` | `""` | App secret for signature verification |
| `WHATSAPP_PHONE_NUMBER_ID` | `""` | Business phone number ID |
| `WHATSAPP_ACCESS_TOKEN` | `""` | Graph API access token |

## Production Configuration

### Database

For production, point `DATABASE_URL` at your Supabase PostgreSQL (or any managed PostgreSQL):

```env
DATABASE_URL=postgresql+asyncpg://user:password@db.supabase.co:5432/postgres
```

Run migrations before first deploy:

```bash
alembic upgrade head
```

### Security Checklist

- [ ] Set `JWT_SECRET` to a strong random value
- [ ] Configure `API_KEYS` with secure, rotatable keys
- [ ] Use TLS for all database connections (add `?sslmode=require` to DATABASE_URL)
- [ ] Never expose the API server directly — put it behind a reverse proxy (nginx, Cloudflare)
- [ ] Set `LANGSMITH_TRACING=false` unless you need trace debugging

### Running the Server

#### Direct

```bash
python run_server.py
```

#### With Uvicorn (production)

```bash
uvicorn api.app:app \
  --host 0.0.0.0 \
  --port 8100 \
  --workers 4 \
  --loop asyncio
```

**Note (Windows)**: On Windows, you must use `asyncio.SelectorEventLoop` due to psycopg compatibility. The `run_server.py` launcher handles this automatically. If using uvicorn directly, you need `loop_factory=asyncio.SelectorEventLoop` in your `asyncio.run()` call.

#### With Docker (Phase 6)

A Dockerfile will be added in Phase 6. It will:
- Use `python:3.12-slim` base image
- Install only production dependencies
- Run with gunicorn + uvicorn workers
- Health check on `/health`

## Infrastructure

### PostgreSQL

- **Version**: 16+ recommended
- **Extensions**: None required (standard JSONB support)
- **Schema**: All tables in `ai` schema (created automatically by Alembic)
- **Connection pooling**: Built-in via SQLAlchemy (configurable via `DB_POOL_SIZE`)
- For high-traffic production: consider PgBouncer in front of PostgreSQL

### Redis

- **Version**: 7+ recommended
- Used for: rate limiting (Phase 3), config cache (Phase 5), session state cache (future)
- Single-node is sufficient for most deployments

### Monitoring

Check service health via:
- `GET /health` — Process alive
- `GET /ready` — Database and Redis connectivity

## Database Maintenance

### Migrations

```bash
# Apply pending migrations
alembic upgrade head

# Check current migration
alembic current

# Generate new migration after ORM changes
alembic revision --autogenerate -m "description"
```

### Cleanup

Old completed sessions can be archived or deleted:

```sql
-- Archive sessions older than 90 days
DELETE FROM ai.messages WHERE session_id IN (
  SELECT session_id FROM ai.sessions
  WHERE status = 'completed' AND completed_at < now() - interval '90 days'
);
DELETE FROM ai.extractions WHERE session_id IN (
  SELECT session_id FROM ai.sessions
  WHERE status = 'completed' AND completed_at < now() - interval '90 days'
);
DELETE FROM ai.sessions
WHERE status = 'completed' AND completed_at < now() - interval '90 days';
```
