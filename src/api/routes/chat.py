"""Chat routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from agent.core.exceptions import SessionCompletedError, SessionNotFoundError
from api.auth import verify_bearer_or_api_key
from api.deps import get_orchestrator

router = APIRouter(prefix="/v1/chat", tags=["chat"])


class SendMessageRequest(BaseModel):
    session_id: str
    message: str
    channel: str | None = None


class SendMessageResponse(BaseModel):
    session_id: str
    response: str
    phase_id: str | None = None
    workflow_complete: bool = False
    extractions: dict[str, Any] | None = None


@router.post("/send", response_model=SendMessageResponse)
async def send_message(
    req: SendMessageRequest,
    _auth: str = Depends(verify_bearer_or_api_key),
):
    orch = get_orchestrator()
    try:
        response = await orch.send_message(req.session_id, req.message, channel=req.channel)
    except SessionNotFoundError:
        raise HTTPException(status_code=404, detail="Session not found")
    except SessionCompletedError as e:
        raise HTTPException(status_code=409, detail=str(e))

    state = await orch.get_session_state(req.session_id)
    return SendMessageResponse(
        session_id=req.session_id,
        response=response,
        phase_id=state.get("active_phase_id") if state else None,
        workflow_complete=state.get("workflow_complete", False) if state else False,
        extractions=state.get("extractions") if state else None,
    )
