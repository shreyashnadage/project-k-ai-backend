"""LangGraph graph builder — the fixed 2-node graph that drives all workflows.

Graph structure (never changes):

    START → run_phase → check_transition ──→ END (wait_for_user)
                ↑              │
                └──────────────┘  (run_again: tool phase or phase advanced)
"""

from __future__ import annotations

from typing import Any

import structlog
from langgraph.graph import END, StateGraph

from agent.configs.store import ConfigStore
from agent.execution.executor import run_phase, run_phase_with_tools
from agent.llm.base import LLMProvider
from agent.orchestration.state import (
    GraphState,
    conversation_to_state,
    state_to_conversation,
)

log = structlog.get_logger(__name__)


def build_graph(config_store: ConfigStore, llm: LLMProvider, checkpointer: Any = None) -> Any:
    """Build and compile the LangGraph StateGraph."""

    async def run_phase_node(state: GraphState) -> dict:
        if state.get("_skip_llm"):
            return {"_skip_llm": False}

        cs = state_to_conversation(state)

        if state.get("first_entry") and cs.active_phase_id:
            workflow = config_store.get_workflow(cs.workflow_id)
            phase_cfg = workflow.get_phase(cs.active_phase_id)
            if phase_cfg:
                policy = config_store.get_policy(phase_cfg.policy_id)
                if policy.allowed_tools:
                    cs = await run_phase_with_tools(cs, config_store, llm)
                    result = conversation_to_state(cs)
                    result["first_entry"] = False
                    return result

        cs = await run_phase(cs, config_store, llm)
        result = conversation_to_state(cs)
        result["first_entry"] = False
        return result

    async def check_transition_node(state: GraphState) -> dict:
        status = state.get("phase_status", "collecting")
        workflow_id = state.get("workflow_id", "")
        phase_id = state.get("active_phase_id", "")

        if status == "collecting":
            return {}

        if status == "escalate":
            return {"workflow_complete": True, "response_to_user": state.get("response_to_user", "")}

        if status == "exit_ready":
            workflow = config_store.get_workflow(workflow_id)
            phase_cfg = workflow.get_phase(phase_id)

            if not phase_cfg:
                return {"workflow_complete": True}

            user_confirmed = state.get("user_confirmed")
            outcome = "completed"

            if phase_id == "recommend_product":
                extractions = state.get("extractions", {})
                accepted = extractions.get("product_accepted", {})
                if isinstance(accepted, dict):
                    outcome = "accepted" if accepted.get("value") else "rejected"
                else:
                    outcome = "accepted" if getattr(accepted, "value", False) else "rejected"

            next_phase = phase_cfg.transitions.get(outcome, "end")

            if next_phase in workflow.terminal_phases:
                return {"workflow_complete": True}

            return {
                "active_phase_id": next_phase,
                "phase_turn_count": 0,
                "phase_status": "phase_transition",
                "pending_confirmation": False,
                "user_confirmed": None,
                "first_entry": True,
            }

        return {}

    def route_after_check(state: GraphState) -> str:
        if state.get("workflow_complete"):
            return "workflow_complete"
        status = state.get("phase_status", "collecting")
        if status == "phase_transition":
            return "run_again"
        if status == "collecting":
            return "wait_for_user"
        if status in ("exit_ready", "escalate"):
            return "run_again"
        return "wait_for_user"

    builder = StateGraph(GraphState)
    builder.add_node("run_phase", run_phase_node)
    builder.add_node("check_transition", check_transition_node)

    builder.set_entry_point("run_phase")
    builder.add_edge("run_phase", "check_transition")
    builder.add_conditional_edges(
        "check_transition",
        route_after_check,
        {
            "wait_for_user": END,
            "run_again": "run_phase",
            "workflow_complete": END,
        },
    )

    return builder.compile(checkpointer=checkpointer)
