"""FastAPI application factory."""

from __future__ import annotations

import sys

if sys.platform == "win32":
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.deps import shutdown_deps
from api.middleware import setup_middleware
from api.routes import chat, health, sessions

import agent.tools.recommend_product  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await shutdown_deps()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Project K AI Service",
        version="0.2.0",
        lifespan=lifespan,
    )

    setup_middleware(app)

    app.include_router(health.router)
    app.include_router(sessions.router)
    app.include_router(chat.router)

    return app


app = create_app()
