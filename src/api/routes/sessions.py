"""Session management routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from agent.core.exceptions import SessionNotFoundError
from api.auth import verify_bearer_or_api_key
from api.deps import get_orchestrator

router = APIRouter(prefix="/v1/sessions", tags=["sessions"])


class CreateSessionRequest(BaseModel):
    workflow_id: str = "loan_consultation"
    language: str = "hi"
    borrower_id: str | None = None
    channel: str | None = None
    channel_user_id: str | None = None


class CreateSessionResponse(BaseModel):
    session_id: str
    greeting: str


class SessionStateResponse(BaseModel):
    session_id: str
    workflow_id: str
    active_phase_id: str | None
    phase_status: str
    total_turn_count: int
    extractions: dict[str, Any]
    workflow_complete: bool


@router.post("", response_model=CreateSessionResponse)
async def create_session(
    req: CreateSessionRequest,
    _auth: str = Depends(verify_bearer_or_api_key),
):
    orch = get_orchestrator()
    sid, greeting = await orch.start_session(
        workflow_id=req.workflow_id,
        language=req.language,
        borrower_id=req.borrower_id,
        channel=req.channel,
        channel_user_id=req.channel_user_id,
    )
    return CreateSessionResponse(session_id=sid, greeting=greeting)


@router.get("/{session_id}", response_model=SessionStateResponse)
async def get_session(
    session_id: str,
    _auth: str = Depends(verify_bearer_or_api_key),
):
    orch = get_orchestrator()
    state = await orch.get_session_state(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionStateResponse(
        session_id=state.get("session_id", session_id),
        workflow_id=state.get("workflow_id", ""),
        active_phase_id=state.get("active_phase_id"),
        phase_status=state.get("phase_status", ""),
        total_turn_count=state.get("total_turn_count", 0),
        extractions=state.get("extractions", {}),
        workflow_complete=state.get("workflow_complete", False),
    )
