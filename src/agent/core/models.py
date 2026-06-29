"""Pydantic models for workflow configs, phase policies, and conversation state."""
from __future__ import annotations

from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field


# ── Extraction spec (what a phase must extract from conversation) ────────────

class EnumValue(BaseModel):
    id: str
    label: str
    indicators: list[str] = []


class ValidationSpec(BaseModel):
    min: int | None = None
    max: int | None = None
    pattern: str | None = None


class ExtractionSpec(BaseModel):
    key: str
    type: Literal["enum", "currency_inr", "integer", "text", "boolean"]
    required: bool = True
    description: str
    values: list[EnumValue] | None = None
    validation: ValidationSpec | None = None
    extraction_hint: str = ""
    if_missing_after_turns: int | None = None


# ── Conversation rules ──────────────────────────────────────────────────────

class ConversationRule(BaseModel):
    id: str
    description: str
    enforcement: Literal["hard", "soft"] = "hard"


# ── Exit action ─────────────────────────────────────────────────────────────

class ExitAction(BaseModel):
    type: Literal["summarize_and_confirm", "silent_advance", "tool_gate"]
    confirmation_template: dict[str, str] | None = None


# ── Phase policy (the behavior spec for one conversational phase) ───────────

class PhasePolicy(BaseModel):
    policy_id: str
    version: str = "1.0"
    objective: str
    persona: str
    extractions: list[ExtractionSpec] = []
    allowed_tools: list[str] = []
    rules: list[ConversationRule] = []
    exit_when: dict[str, Any] = {}
    exit_action: ExitAction
    max_turns: int = 10


# ── Workflow config (the phase DAG) ─────────────────────────────────────────

class PhaseConfig(BaseModel):
    id: str
    policy_id: str
    transitions: dict[str, str]
    interrupt_before: bool = False


class WorkflowConfig(BaseModel):
    workflow_id: str
    version: str = "1.0"
    display_name: str
    trigger_intents: list[str] = []
    entry_message: dict[str, str] = {}
    phases: list[PhaseConfig]
    terminal_phases: list[str] = ["end"]

    def get_phase(self, phase_id: str) -> PhaseConfig | None:
        for p in self.phases:
            if p.id == phase_id:
                return p
        return None


# ── Conversation state (flows through LangGraph) ───────────────────────────

class ExtractionValue(BaseModel):
    value: Any
    confirmed: bool = False
    source_turn: int = 0


class ToolResultRecord(BaseModel):
    tool: str
    result: dict[str, Any]
    phase: str
    turn: int = 0


class ConversationState(BaseModel):
    """Full conversation state — serialized to/from LangGraph state dict."""
    session_id: str = ""
    borrower_id: str | None = None
    language: str = "hi"
    channel: str = "web"

    messages: list[dict[str, str]] = []
    last_user_message: str = ""

    workflow_id: str = ""
    active_phase_id: str = ""
    phase_turn_count: int = 0
    total_turn_count: int = 0

    extractions: dict[str, ExtractionValue] = {}
    tool_results: list[ToolResultRecord] = []

    phase_status: str = "collecting"
    response_to_user: str = ""
    pending_confirmation: bool = False
    user_confirmed: bool | None = None
    workflow_complete: bool = False
