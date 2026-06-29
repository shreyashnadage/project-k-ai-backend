"""LangGraph AsyncPostgresSaver setup."""

from __future__ import annotations

import sys

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from agent.core.settings import Settings

if sys.platform == "win32":
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def get_checkpointer_connection_string(settings: Settings | None = None) -> str:
    if settings is None:
        from agent.core.settings import get_settings
        settings = get_settings()
    url = settings.database_url
    if url.startswith("postgresql+asyncpg://"):
        url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
    return url


async def create_checkpointer(settings: Settings | None = None) -> AsyncPostgresSaver:
    import psycopg
    conn_str = get_checkpointer_connection_string(settings)
    conn = await psycopg.AsyncConnection.connect(conn_str, autocommit=True, prepare_threshold=0)
    checkpointer = AsyncPostgresSaver(conn)
    await checkpointer.setup()
    return checkpointer
