"""SessionManager — DB-backed session CRUD."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agent.core.exceptions import SessionNotFoundError
from agent.db.models import (
    ChannelBindingModel,
    ExtractionModel,
    MessageModel,
    SessionModel,
    ToolResultModel,
)

log = structlog.get_logger(__name__)


class SessionManager:

    async def create_session(
        self,
        db: AsyncSession,
        session_id: str,
        workflow_id: str,
        language: str = "hi",
        borrower_id: str | None = None,
        channel: str | None = None,
        channel_user_id: str | None = None,
    ) -> SessionModel:
        session = SessionModel(
            session_id=session_id,
            borrower_id=borrower_id,
            workflow_id=workflow_id,
            language=language,
            status="active",
            active_phase_id=None,
        )
        db.add(session)

        if channel:
            binding = ChannelBindingModel(
                session_id=session_id,
                channel=channel,
                channel_user_id=channel_user_id,
            )
            db.add(binding)

        await db.flush()
        return session

    async def get_session(self, db: AsyncSession, session_id: str) -> SessionModel:
        result = await db.execute(
            select(SessionModel).where(SessionModel.session_id == session_id)
        )
        session = result.scalar_one_or_none()
        if session is None:
            raise SessionNotFoundError(f"Session not found: {session_id}")
        return session

    async def update_session_state(
        self,
        db: AsyncSession,
        session_id: str,
        active_phase_id: str | None = None,
        status: str | None = None,
    ) -> None:
        values: dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}
        if active_phase_id is not None:
            values["active_phase_id"] = active_phase_id
        if status is not None:
            values["status"] = status
            if status == "completed":
                values["completed_at"] = datetime.now(timezone.utc)
        await db.execute(
            update(SessionModel)
            .where(SessionModel.session_id == session_id)
            .values(**values)
        )

    async def save_message(
        self,
        db: AsyncSession,
        session_id: str,
        role: str,
        content: str,
        turn_number: int,
        phase_id: str | None = None,
        channel: str | None = None,
        extractions_json: dict | None = None,
        tool_calls_json: dict | None = None,
    ) -> None:
        msg = MessageModel(
            session_id=session_id,
            role=role,
            content=content,
            channel=channel,
            phase_id=phase_id,
            turn_number=turn_number,
            extractions_json=extractions_json,
            tool_calls_json=tool_calls_json,
        )
        db.add(msg)

    async def save_extractions(
        self,
        db: AsyncSession,
        session_id: str,
        phase_id: str,
        extractions: dict[str, dict],
        turn_number: int,
    ) -> None:
        for key, value in extractions.items():
            existing = await db.execute(
                select(ExtractionModel).where(
                    ExtractionModel.session_id == session_id,
                    ExtractionModel.key == key,
                )
            )
            row = existing.scalar_one_or_none()
            if row:
                row.value = value
                row.source_turn = turn_number
                row.confirmed = value.get("confirmed", False) if isinstance(value, dict) else False
            else:
                db.add(ExtractionModel(
                    session_id=session_id,
                    phase_id=phase_id,
                    key=key,
                    value=value,
                    confirmed=value.get("confirmed", False) if isinstance(value, dict) else False,
                    source_turn=turn_number,
                ))

    async def save_tool_result(
        self,
        db: AsyncSession,
        session_id: str,
        tool_name: str,
        phase_id: str,
        input_json: dict,
        result_json: dict,
        turn_number: int,
        duration_ms: int | None = None,
    ) -> None:
        db.add(ToolResultModel(
            session_id=session_id,
            tool_name=tool_name,
            phase_id=phase_id,
            input_json=input_json,
            result_json=result_json,
            turn_number=turn_number,
            duration_ms=duration_ms,
        ))

    async def find_active_session_for_user(
        self,
        db: AsyncSession,
        channel: str,
        channel_user_id: str,
    ) -> str | None:
        """Find the most recent active session for a channel user (cross-channel resumption)."""
        result = await db.execute(
            select(ChannelBindingModel.session_id)
            .join(SessionModel, SessionModel.session_id == ChannelBindingModel.session_id)
            .where(
                ChannelBindingModel.channel == channel,
                ChannelBindingModel.channel_user_id == channel_user_id,
                SessionModel.status == "active",
            )
            .order_by(SessionModel.created_at.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        return row
