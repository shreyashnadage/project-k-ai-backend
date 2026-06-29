"""LangGraph state definitions and converters.

GraphState is a flat TypedDict (LangGraph requirement).
These helpers convert between GraphState ↔ ConversationState (Pydantic).
"""

from __future__ import annotations

from typing import TypedDict

from agent.core.models import ConversationState, ExtractionValue, ToolResultRecord


class GraphState(TypedDict, total=False):
    session_id: str
    language: str
    messages: list[dict[str, str]]
    last_user_message: str
    workflow_id: str
    active_phase_id: str
    phase_turn_count: int
    total_turn_count: int
    extractions: dict
    tool_results: list[dict]
    phase_status: str
    response_to_user: str
    pending_confirmation: bool
    user_confirmed: bool | None
    workflow_complete: bool
    first_entry: bool
    _skip_llm: bool


def state_to_conversation(gs: GraphState) -> ConversationState:
    """Convert LangGraph flat dict → ConversationState Pydantic model."""
    extractions = {}
    for k, v in (gs.get("extractions") or {}).items():
        if isinstance(v, dict):
            extractions[k] = ExtractionValue(**v)
        elif isinstance(v, ExtractionValue):
            extractions[k] = v

    tool_results = []
    for tr in gs.get("tool_results") or []:
        if isinstance(tr, dict):
            tool_results.append(ToolResultRecord(**tr))
        elif isinstance(tr, ToolResultRecord):
            tool_results.append(tr)

    return ConversationState(
        session_id=gs.get("session_id", ""),
        language=gs.get("language", "hi"),
        messages=list(gs.get("messages") or []),
        last_user_message=gs.get("last_user_message", ""),
        workflow_id=gs.get("workflow_id", ""),
        active_phase_id=gs.get("active_phase_id", ""),
        phase_turn_count=gs.get("phase_turn_count", 0),
        total_turn_count=gs.get("total_turn_count", 0),
        extractions=extractions,
        tool_results=tool_results,
        phase_status=gs.get("phase_status", "collecting"),
        response_to_user=gs.get("response_to_user", ""),
        pending_confirmation=gs.get("pending_confirmation", False),
        user_confirmed=gs.get("user_confirmed"),
        workflow_complete=gs.get("workflow_complete", False),
    )


def conversation_to_state(cs: ConversationState) -> dict:
    """Convert ConversationState → flat dict for LangGraph."""
    return {
        "session_id": cs.session_id,
        "language": cs.language,
        "messages": cs.messages,
        "last_user_message": cs.last_user_message,
        "workflow_id": cs.workflow_id,
        "active_phase_id": cs.active_phase_id,
        "phase_turn_count": cs.phase_turn_count,
        "total_turn_count": cs.total_turn_count,
        "extractions": {k: v.model_dump() for k, v in cs.extractions.items()},
        "tool_results": [tr.model_dump() for tr in cs.tool_results],
        "phase_status": cs.phase_status,
        "response_to_user": cs.response_to_user,
        "pending_confirmation": cs.pending_confirmation,
        "user_confirmed": cs.user_confirmed,
        "workflow_complete": cs.workflow_complete,
    }
