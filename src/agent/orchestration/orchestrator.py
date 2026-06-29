"""Orchestrator — wraps LangGraph with DB-backed session persistence."""

from __future__ import annotations

from typing import Any

import structlog
from ulid import ULID

from agent.configs.store import ConfigStore
from agent.core.exceptions import SessionCompletedError, SessionNotFoundError
from agent.db.session import get_db_session
from agent.llm.base import LLMProvider
from agent.orchestration.checkpointer import create_checkpointer
from agent.orchestration.graph import build_graph
from agent.orchestration.state import GraphState
from agent.sessions.manager import SessionManager

log = structlog.get_logger(__name__)


class Orchestrator:

    def __init__(self, config_store: ConfigStore, llm: LLMProvider) -> None:
        self._config_store = config_store
        self._llm = llm
        self._session_mgr = SessionManager()
        self._checkpointer = None
        self._graph = None

    async def _ensure_initialized(self) -> None:
        if self._checkpointer is None:
            self._checkpointer = await create_checkpointer()
            self._graph = build_graph(self._config_store, self._llm, checkpointer=self._checkpointer)

    async def start_session(
        self,
        workflow_id: str = "loan_consultation",
        language: str = "hi",
        session_id: str | None = None,
        borrower_id: str | None = None,
        channel: str | None = None,
        channel_user_id: str | None = None,
    ) -> tuple[str, str]:
        await self._ensure_initialized()

        sid = session_id or f"ses_{ULID()}"
        workflow = self._config_store.get_workflow(workflow_id)
        first_phase = workflow.phases[0].id
        greeting = workflow.entry_message.get(language, workflow.entry_message.get("hi", ""))

        async with get_db_session() as db:
            await self._session_mgr.create_session(
                db, sid, workflow_id, language, borrower_id, channel, channel_user_id,
            )
            await self._session_mgr.update_session_state(db, sid, active_phase_id=first_phase)
            await self._session_mgr.save_message(
                db, sid, "assistant", greeting, turn_number=0, phase_id=first_phase, channel=channel,
            )

        initial_state: GraphState = {
            "session_id": sid,
            "language": language,
            "messages": [{"role": "assistant", "content": greeting}],
            "last_user_message": "",
            "workflow_id": workflow_id,
            "active_phase_id": first_phase,
            "phase_turn_count": 0,
            "total_turn_count": 0,
            "extractions": {},
            "tool_results": [],
            "phase_status": "collecting",
            "response_to_user": greeting,
            "pending_confirmation": False,
            "user_confirmed": None,
            "workflow_complete": False,
            "first_entry": False,
        }

        config = {"configurable": {"thread_id": sid}}
        initial_state["_skip_llm"] = True
        await self._graph.ainvoke(initial_state, config)

        return sid, greeting

    async def send_message(
        self,
        session_id: str,
        message: str,
        channel: str | None = None,
    ) -> str:
        await self._ensure_initialized()

        async with get_db_session() as db:
            session_row = await self._session_mgr.get_session(db, session_id)
            if session_row.status == "completed":
                raise SessionCompletedError("Session already completed.")

        config = {"configurable": {"thread_id": session_id}}

        checkpoint = await self._checkpointer.aget(config)
        if checkpoint is None:
            raise SessionNotFoundError(f"No checkpoint for session: {session_id}")

        prev_state = checkpoint["channel_values"]
        turn = prev_state.get("total_turn_count", 0)

        prev_state["last_user_message"] = message
        result = await self._graph.ainvoke(prev_state, config)

        response = result.get("response_to_user", "")
        new_turn = result.get("total_turn_count", turn + 1)

        if result.get("workflow_complete") and not response:
            lang = result.get("language", "hi")
            response = (
                "Bahut accha! Aapki loan consultation complete ho gayi hai. Jaldi hi hum aapko best offers lekar aayenge! 🙏"
                if lang == "hi" else
                "Great! Your loan consultation is complete. We'll get back to you with the best offers soon! 🙏"
            )

        async with get_db_session() as db:
            await self._session_mgr.save_message(
                db, session_id, "user", message, turn_number=new_turn,
                phase_id=result.get("active_phase_id"), channel=channel,
            )
            await self._session_mgr.save_message(
                db, session_id, "assistant", response, turn_number=new_turn,
                phase_id=result.get("active_phase_id"), channel=channel,
            )

            extractions = result.get("extractions", {})
            if extractions:
                await self._session_mgr.save_extractions(
                    db, session_id, result.get("active_phase_id", ""),
                    extractions, new_turn,
                )

            tool_results = result.get("tool_results", [])
            for tr in tool_results:
                if isinstance(tr, dict) and tr.get("tool_name"):
                    await self._session_mgr.save_tool_result(
                        db, session_id, tr["tool_name"],
                        result.get("active_phase_id", ""),
                        tr.get("input", {}), tr.get("data", {}),
                        new_turn,
                    )

            new_status = "completed" if result.get("workflow_complete") else "active"
            await self._session_mgr.update_session_state(
                db, session_id,
                active_phase_id=result.get("active_phase_id"),
                status=new_status,
            )

        return response

    async def get_session_state(self, session_id: str) -> dict[str, Any] | None:
        await self._ensure_initialized()
        config = {"configurable": {"thread_id": session_id}}
        checkpoint = await self._checkpointer.aget(config)
        if checkpoint is None:
            return None
        return dict(checkpoint["channel_values"])

    async def close(self) -> None:
        if self._checkpointer is not None:
            await self._checkpointer.conn.close()
