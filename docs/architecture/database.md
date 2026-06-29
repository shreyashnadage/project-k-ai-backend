# Database Architecture

## Overview

Project K AI uses PostgreSQL with a dedicated `ai` schema, sharing the Supabase database with the backend service (`cloudplatform` schema). Redis provides caching and rate limiting.

## Schema: `ai`

All tables live in the `ai` schema to isolate from other services.

### Tables

#### `ai.sessions`

One row per conversation session.

| Column | Type | Description |
|--------|------|-------------|
| `session_id` | `VARCHAR(36)` PK | ULID-based ID (`ses_{ulid}`) |
| `borrower_id` | `VARCHAR(36)` | FK to the platform's client/borrower |
| `workflow_id` | `VARCHAR(80)` | Which workflow config drives this session |
| `language` | `VARCHAR(5)` | `hi`, `en`, etc. |
| `status` | `VARCHAR(20)` | `active`, `completed`, `abandoned`, `escalated` |
| `active_phase_id` | `VARCHAR(80)` | Current phase in the workflow |
| `created_at` | `TIMESTAMPTZ` | Session start time |
| `updated_at` | `TIMESTAMPTZ` | Last activity |
| `completed_at` | `TIMESTAMPTZ` | When the workflow finished |
| `metadata_json` | `JSONB` | Extensible metadata |

**Indexes**: `(borrower_id, status)`, `(created_at)`

#### `ai.channel_bindings`

Tracks which channels (WhatsApp, web, etc.) have been used in a session. Enables cross-channel session resumption.

| Column | Type | Description |
|--------|------|-------------|
| `id` | `SERIAL` PK | |
| `session_id` | `VARCHAR(36)` | FK to sessions |
| `channel` | `VARCHAR(20)` | `whatsapp`, `web`, `sms` |
| `channel_user_id` | `VARCHAR(255)` | Phone number, platform user ID |
| `bound_at` | `TIMESTAMPTZ` | When this channel was first used |

**Constraints**: `UNIQUE(session_id, channel)`  
**Indexes**: `(channel, channel_user_id)`

#### `ai.messages`

Full conversation audit trail.

| Column | Type | Description |
|--------|------|-------------|
| `message_id` | `SERIAL` PK | |
| `session_id` | `VARCHAR(36)` | FK to sessions |
| `role` | `VARCHAR(10)` | `user`, `assistant`, `system` |
| `content` | `TEXT` | Message text |
| `channel` | `VARCHAR(20)` | Which channel this message came through |
| `phase_id` | `VARCHAR(80)` | Which phase was active |
| `turn_number` | `INTEGER` | Turn counter within the session |
| `extractions_json` | `JSONB` | Extractions captured this turn |
| `tool_calls_json` | `JSONB` | Tools invoked this turn |
| `created_at` | `TIMESTAMPTZ` | |

**Indexes**: `(session_id, turn_number)`

#### `ai.extractions`

Denormalized extraction data for analytics queries.

| Column | Type | Description |
|--------|------|-------------|
| `id` | `SERIAL` PK | |
| `session_id` | `VARCHAR(36)` | FK to sessions |
| `phase_id` | `VARCHAR(80)` | Which phase extracted this |
| `key` | `VARCHAR(80)` | Extraction key (e.g., `funding_trigger`) |
| `value` | `JSONB` | `{value, confirmed, source_turn}` |
| `confirmed` | `BOOLEAN` | Whether the user confirmed this value |
| `source_turn` | `INTEGER` | Which turn this was extracted from |

**Constraints**: `UNIQUE(session_id, key)`

#### `ai.tool_results`

Records of every tool invocation.

| Column | Type | Description |
|--------|------|-------------|
| `id` | `SERIAL` PK | |
| `session_id` | `VARCHAR(36)` | |
| `tool_name` | `VARCHAR(80)` | Tool code (e.g., `recommend_product`) |
| `phase_id` | `VARCHAR(80)` | |
| `input_json` | `JSONB` | Extractions passed to the tool |
| `result_json` | `JSONB` | Tool output |
| `turn_number` | `INTEGER` | |
| `duration_ms` | `INTEGER` | Execution time |

#### `ai.audit_log`

System-wide event log for compliance and debugging.

| Column | Type | Description |
|--------|------|-------------|
| `id` | `BIGSERIAL` PK | |
| `event_type` | `VARCHAR(40)` | e.g., `session.created`, `phase.transition` |
| `session_id` | `VARCHAR(36)` | |
| `borrower_id` | `VARCHAR(36)` | |
| `channel` | `VARCHAR(20)` | |
| `detail_json` | `JSONB` | Event-specific payload |
| `created_at` | `TIMESTAMPTZ` | |

**Indexes**: `(session_id, created_at)`, `(event_type, created_at)`

#### `ai.config_versions`

Versioned config storage for hot-reload (Phase 5).

| Column | Type | Description |
|--------|------|-------------|
| `id` | `SERIAL` PK | |
| `config_type` | `VARCHAR(20)` | `workflow` or `policy` |
| `config_id` | `VARCHAR(80)` | e.g., `loan_consultation` |
| `version` | `VARCHAR(20)` | Semantic version |
| `config_json` | `JSONB` | Full config document |
| `is_active` | `BOOLEAN` | Whether this version is live |
| `created_by` | `VARCHAR(80)` | Who uploaded it |

**Constraints**: `UNIQUE(config_type, config_id, version)`

## Dual-Layer Persistence

### Layer 1: LangGraph Checkpoints

The `AsyncPostgresSaver` (from `langgraph-checkpoint-postgres`) stores graph state in its own `checkpoints` table. This is opaque to application code — LangGraph reads and writes it automatically during `graph.ainvoke()`.

- **Thread ID** = Session ID (1:1 mapping)
- Contains the full `GraphState` dict (messages, extractions, phase status, etc.)
- Enables session resumption across process restarts

### Layer 2: Application Tables

The `ai.*` tables store queryable, structured business data:

- **Why both?** LangGraph checkpoints are binary blobs optimized for graph resumption, not for SQL queries like "how many sessions extracted `receivable_delay` this week?" The application tables are denormalized for analytics.
- **Write flow**: After each `graph.ainvoke()`, the `Orchestrator` writes to both layers — LangGraph handles its own checkpoints, then the `SessionManager` writes to `ai.messages`, `ai.extractions`, and updates `ai.sessions`.

## Migrations

Database migrations are managed by [Alembic](https://alembic.sqlalchemy.org/).

```bash
# Generate a new migration after changing ORM models
alembic revision --autogenerate -m "description"

# Apply all pending migrations
alembic upgrade head

# Roll back one migration
alembic downgrade -1

# Show current migration state
alembic current
```

The Alembic `env.py` automatically creates the `ai` schema if it doesn't exist.
