"""FastAPI dependency injection."""

from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from agent.configs.store import ConfigStore
from agent.core.settings import Settings, get_settings
from agent.db.session import get_db_session
from agent.llm.sarvam import SarvamClient
from agent.orchestration.orchestrator import Orchestrator

_orchestrator: Orchestrator | None = None
_llm: SarvamClient | None = None


def get_config_store() -> ConfigStore:
    return ConfigStore()


def get_llm(settings: Settings | None = None) -> SarvamClient:
    global _llm
    if _llm is None:
        if settings is None:
            settings = get_settings()
        _llm = SarvamClient(api_key=settings.sarvam_api_key, model=settings.sarvam_model)
    return _llm


def get_orchestrator() -> Orchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = Orchestrator(
            config_store=get_config_store(),
            llm=get_llm(),
        )
    return _orchestrator


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with get_db_session() as session:
        yield session


async def shutdown_deps() -> None:
    global _orchestrator, _llm
    if _orchestrator is not None:
        await _orchestrator.close()
        _orchestrator = None
    if _llm is not None:
        await _llm.close()
        _llm = None
