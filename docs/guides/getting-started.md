# Getting Started

## Prerequisites

- Python 3.12+
- Docker Desktop (for PostgreSQL and Redis)
- A Sarvam AI API key ([sarvam.ai](https://www.sarvam.ai/))

## Installation

### 1. Clone the repository

```bash
git clone <repo-url>
cd project-k-ai
```

### 2. Create a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
# Core + database + API + dev tools
pip install -e ".[db,api,dev]"
```

The dependency groups:
- Core (always installed): LangGraph, Pydantic, httpx, structlog
- `db`: PostgreSQL, Redis, Alembic, LangGraph checkpointer
- `api`: FastAPI, uvicorn, auth libraries
- `dev`: pytest, pytest-asyncio

### 4. Start infrastructure

```bash
docker compose up -d
```

This starts:
- **PostgreSQL 16** on `localhost:5432` (user: `project_k`, password: `dev_password`, database: `project_k`)
- **Redis 7** on `localhost:6379`

### 5. Run database migrations

```bash
alembic upgrade head
```

This creates the `ai` schema and all tables.

### 6. Configure environment

Create a `.env` file in the project root:

```env
SARVAM_API_KEY=your_api_key_here
SARVAM_MODEL=sarvam-30b
LANGSMITH_TRACING=false
```

See [Deployment Guide](deployment.md) for all available environment variables.

## Running the Agent

### CLI Mode (for testing)

```bash
# Windows
set PYTHONPATH=src && python -m agent.cli

# macOS/Linux
PYTHONPATH=src python -m agent.cli
```

The CLI starts an interactive conversation. Type messages and press Enter. Special commands:
- `state` — Show current session state (phase, extractions, turn count)
- `quit` / `exit` / `bye` — End the conversation

For English mode: add `--en` flag.

### API Server Mode

```bash
python run_server.py
```

The server starts on `http://localhost:8100`. Test it:

```bash
# Health check
curl http://localhost:8100/health

# Create a session
curl -X POST http://localhost:8100/v1/sessions \
  -H "Content-Type: application/json" \
  -d '{"workflow_id": "loan_consultation", "language": "hi"}'

# Send a message (use the session_id from above)
curl -X POST http://localhost:8100/v1/chat/send \
  -H "Content-Type: application/json" \
  -d '{"session_id": "ses_...", "message": "Mujhe 5 lakh chahiye stock kharidne ke liye"}'
```

## Example Conversation

Here's what a typical 3-turn conversation looks like:

**Turn 1 — User describes their need:**

```
You: Mere customers ne payment nahi diya, 3 lakh pending hai, is mahine chahiye

Agent: Accha, toh main samajh gaya:
• Zaroorat: customer payments pending
• Raqam: ₹3,00,000
• Kab tak: is mahine

Kya yeh sahi hai?
```

The agent extracted 3-4 fields from a single message (funding_trigger, approximate_amount, urgency_timeline, possibly repayment_source).

**Turn 2 — User confirms:**

```
You: Haan bilkul sahi hai

Agent: Aapke business ke liye maine 'Invoice se turant paisa' loan dekha hai.
Aapke customers ne abhi tak pay nahi kiya — aap un invoices ke basis par
turant paisa le sakte hain. Jab customer pay karega, loan khatam.
Rate: 10-16% PA, 30-90 din ke liye.
Kya aap aage badhna chahenge?
```

Phase transitioned to `recommend_product`. The `recommend_product` tool ran automatically and matched `receivable_delay` → Invoice Discounting.

**Turn 3 — User accepts:**

```
You: Haan ye theek hai

Agent: Bahut accha! Aapki loan consultation complete ho gayi hai.
Jaldi hi hum aapko best offers lekar aayenge! 🙏
```

Workflow complete.

## Project Structure

```
project-k-ai/
├── config/                    # Conversation configs (JSON)
│   ├── workflows/             # Workflow definitions
│   └── policies/              # Phase policies
├── src/
│   ├── agent/                 # Core library (no FastAPI deps)
│   └── api/                   # HTTP API shell
├── tests/                     # Integration tests
├── alembic/                   # Database migrations
├── docker-compose.yml         # PostgreSQL + Redis
├── pyproject.toml             # Python package config
├── run_server.py              # Dev server launcher
└── .env                       # Environment variables
```

## Next Steps

- [Architecture Overview](../architecture/overview.md) — Understand the system design
- [Config Guide: Workflows](../config/workflows.md) — Create new conversation flows
- [Config Guide: Policies](../config/policies.md) — Define phase behaviors
- [Adding a New Workflow](adding-a-workflow.md) — Step-by-step tutorial
- [API Reference](../api/reference.md) — HTTP endpoint documentation
