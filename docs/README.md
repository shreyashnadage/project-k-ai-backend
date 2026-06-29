# Project K AI — Documentation

Config-driven conversational loan agent for Indian MSMEs, built on OCEN 4.0.

## What is Project K AI?

Project K AI is the intelligence layer of a Loan Service Provider (LSP) platform. It conducts natural conversations with micro, small, and medium enterprise (MSME) owners — in Hindi, English, or Hinglish — to understand their funding needs, extract structured loan parameters, and recommend the right OCEN 4.0 loan product. No forms, no jargon, just a conversation.

## Documentation Map

| Document | What it covers |
|----------|----------------|
| [Architecture Overview](architecture/overview.md) | System design, package structure, data flow |
| [Architecture — Core Concepts](architecture/core-concepts.md) | Phases, policies, extractions, tool registry, LLM protocol |
| [Architecture — Database](architecture/database.md) | Schema design, persistence strategy, checkpointing |
| [Config Guide — Workflows](config/workflows.md) | How to define conversation workflows |
| [Config Guide — Policies](config/policies.md) | How to write phase policies (extractions, rules, personas) |
| [Config Guide — Tools](config/tools.md) | How to build and register custom tools |
| [API Reference](api/reference.md) | HTTP endpoints, request/response schemas |
| [API Reference — Authentication](api/authentication.md) | API key and JWT auth |
| [Getting Started](guides/getting-started.md) | Local setup, first run, dev workflow |
| [Deployment Guide](guides/deployment.md) | Production configuration, Docker, environment variables |
| [Adding a New Workflow](guides/adding-a-workflow.md) | Step-by-step: new workflow from scratch |

## Quick Start

```bash
# Clone and set up
git clone <repo-url> && cd project-k-ai
python -m venv .venv && .venv\Scripts\activate  # Windows
pip install -e ".[db,api,dev]"

# Start infrastructure
docker compose up -d

# Run database migrations
alembic upgrade head

# Configure environment
cp .env.example .env  # Edit with your Sarvam API key

# Start the API server
python run_server.py

# Or test via CLI
PYTHONPATH=src python -m agent.cli
```

## Architecture at a Glance

```
User (WhatsApp / Web / CLI)
    │
    ▼
┌─────────────────────────────┐
│  API Layer (src/api/)       │  ← FastAPI, auth, middleware
│  Thin shell — will move to  │
│  its own repo eventually    │
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│  Agent Core (src/agent/)    │  ← Pure library, no FastAPI deps
│                             │
│  Orchestrator               │  Session lifecycle + LangGraph
│    ├─ ConfigStore           │  JSON configs (workflow + policy)
│    ├─ PhaseExecutor         │  Guardrails → Extract → Respond
│    ├─ ToolRegistry          │  Config-driven tool dispatch
│    └─ SessionManager        │  DB-backed session CRUD
└─────────────┬───────────────┘
              │
    ┌─────────┼─────────┐
    ▼         ▼         ▼
 Sarvam   PostgreSQL  Redis
  LLM     (ai schema)
```
