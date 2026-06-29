# Architecture Overview

## Design Principles

1. **Config-driven, not code-driven.** Conversation behavior — what to extract, what rules to enforce, what persona to adopt — is defined in JSON configs. Adding a new loan product or changing conversation flow requires zero code changes.

2. **Core library, thin API shell.** The `src/agent/` package is a self-contained Python library with no FastAPI dependency. The `src/api/` package is a thin HTTP shell that will eventually move to its own repository. Any interface (WhatsApp, SMS, voice) can import and use the agent library directly.

3. **Deterministic where possible, LLM where necessary.** The LLM handles natural language understanding and generation. Everything else — product matching, phase transitions, exit conditions, tool dispatch — is deterministic code driven by config.

4. **Dual-layer persistence.** LangGraph checkpoints handle graph state resumption. Application tables (`ai` schema) store queryable business data for analytics and audit.

## Package Structure

```
src/
├── agent/                        # Core library (zero FastAPI deps)
│   ├── core/                     # Foundation
│   │   ├── models.py             # Pydantic models: WorkflowConfig, PhasePolicy, etc.
│   │   ├── settings.py           # Environment config (pydantic-settings)
│   │   └── exceptions.py         # Exception hierarchy
│   ├── llm/                      # LLM abstraction
│   │   ├── base.py               # LLMProvider Protocol
│   │   └── sarvam.py             # Sarvam AI client (sarvam-30b)
│   ├── configs/                  # Configuration management
│   │   ├── store.py              # ConfigStore (load, cache, retrieve)
│   │   └── loader.py             # JSON file reader
│   ├── orchestration/            # Session + graph management
│   │   ├── orchestrator.py       # Main entry point: start_session, send_message
│   │   ├── graph.py              # LangGraph StateGraph builder
│   │   ├── state.py              # GraphState TypedDict + converters
│   │   └── checkpointer.py       # AsyncPostgresSaver setup
│   ├── execution/                # Per-turn engine
│   │   ├── executor.py           # Phase executor (the workhorse)
│   │   ├── extraction.py         # Dynamic JSON Schema builder + merge
│   │   └── guardrails.py         # PII redaction, scope check, rule enforcement
│   ├── tools/                    # Pluggable tool system
│   │   ├── base.py               # ToolProtocol, ToolContext, ToolResult
│   │   ├── registry.py           # ToolRegistry (decorator-based registration)
│   │   └── recommend_product.py  # Product recommendation engine
│   ├── sessions/                 # Session persistence
│   │   └── manager.py            # SessionManager (DB CRUD)
│   ├── db/                       # Database infrastructure
│   │   ├── engine.py             # Async SQLAlchemy engine
│   │   ├── session.py            # Async session factory
│   │   ├── models.py             # ORM models (ai schema)
│   │   └── redis.py              # Redis connection pool
│   ├── channels/                 # Channel adapters (Phase 4)
│   └── observability/            # Logging, metrics, tracing (Phase 5)
│
└── api/                          # Thin API shell (will move to own repo)
    ├── app.py                    # FastAPI app factory
    ├── deps.py                   # Dependency injection
    ├── auth.py                   # API key + JWT verification
    ├── middleware.py              # Request ID, timing, error handling
    └── routes/
        ├── health.py             # GET /health, GET /ready
        ├── sessions.py           # POST /v1/sessions, GET /v1/sessions/{id}
        └── chat.py               # POST /v1/chat/send
```

## Data Flow: One Conversation Turn

```
1. User message arrives (via API or CLI)
         │
2. Orchestrator loads checkpoint from PostgreSQL (LangGraph)
         │
3. Graph invokes run_phase_node:
    a. Load PhasePolicy from ConfigStore
    b. Inbound guardrails: PII redaction, scope check
    c. If pending confirmation → detect yes/no
    d. Extract structured data via LLM (structured_output)
    e. Merge extractions into state
    f. Check exit conditions (all required fields filled?)
    g. If exit → summarize_and_confirm or invoke tools
    h. Generate conversational response via LLM (chat)
    i. Outbound guardrails: enforce rules (no jargon, etc.)
         │
4. Graph invokes check_transition_node:
    a. If phase complete → look up transitions → advance or end
    b. If tools needed in new phase → loop back to run_phase
         │
5. Orchestrator saves:
    - LangGraph checkpoint (automatic via checkpointer)
    - Messages to ai.messages
    - Extractions to ai.extractions
    - Session state to ai.sessions
         │
6. Response returned to user
```

## Session Lifecycle

```
                 start_session()
                      │
                      ▼
    ┌─────────────────────────────────┐
    │  Status: active                 │
    │  Phase: understand_need         │
    │                                 │
    │  User messages → extraction     │
    │  → confirmation → phase advance │
    └────────────────┬────────────────┘
                     │ all phases done
                     ▼
    ┌─────────────────────────────────┐
    │  Status: completed              │
    │  Further messages → 409 error   │
    └─────────────────────────────────┘
```

## Session ID Format

Format: `ses_{ULID}` — e.g., `ses_01KWAF830KEP6H2Q2QMKZFZQ8G`

- **ULID**: Time-ordered, lexicographically sortable, 128-bit
- Better PostgreSQL index locality than UUID v4
- No channel or user encoding in the ID — that metadata lives in `ai.channel_bindings`
- Used directly as LangGraph `thread_id` (1:1 mapping)
