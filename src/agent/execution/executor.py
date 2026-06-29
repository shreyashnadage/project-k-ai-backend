"""Phase executor — the engine that runs one conversational turn within a phase.

This is the workhorse. It:
1. Loads the phase policy from config
2. Runs inbound guardrails
3. Handles confirmation responses
4. Extracts structured data from user message via LLM
5. Checks exit conditions
6. Generates the next conversational response via LLM
7. Runs outbound guardrails
"""

from __future__ import annotations

from typing import Any

import structlog

from agent.configs.store import ConfigStore
from agent.execution.extraction import (
    build_extraction_prompt,
    build_extraction_schema,
    get_missing_required,
    merge_extractions,
)
from agent.execution.guardrails import (
    check_scope,
    enforce_outbound_rules,
    redact_pii,
)
from agent.llm.base import LLMProvider
from agent.core.models import (
    ConversationState,
    ExtractionValue,
    PhasePolicy,
    ToolResultRecord,
)
from agent.tools.base import ToolContext
from agent.tools.registry import tool_registry

log = structlog.get_logger(__name__)


OFF_TOPIC_RESPONSES = {
    "hi": "Main sirf business loan mein madad kar sakta hoon. Toh bataiye, aapko funding ki kya zaroorat hai?",
    "en": "I can only help with business loans. So tell me, what do you need funding for?",
}


async def detect_confirmation(text: str) -> bool:
    """Simple heuristic to detect if user confirmed a summary."""
    lower = text.lower().strip()
    positives = {"haan", "ha", "han", "yes", "y", "sahi", "sahi hai", "correct",
                 "theek", "theek hai", "thik", "thik hai", "ok", "okay", "chalo",
                 "bilkul", "ji", "ji haan", "proceed", "aage badho", "right"}
    if lower in positives:
        return True
    if any(p in lower for p in ["sahi hai", "theek hai", "haan ji", "yes correct"]):
        return True
    return False


async def run_phase(
    state: ConversationState,
    config_store: ConfigStore,
    llm: LLMProvider,
) -> ConversationState:
    """Execute one turn of the current phase. Returns updated state."""

    workflow = config_store.get_workflow(state.workflow_id)
    phase_cfg = workflow.get_phase(state.active_phase_id)
    if not phase_cfg:
        state.phase_status = "error"
        state.response_to_user = "Something went wrong. Please try again."
        return state

    policy = config_store.get_policy(phase_cfg.policy_id)
    user_msg = state.last_user_message
    lang = state.language

    # ── 1. Inbound guardrails ───────────────────────────────────────────
    clean_msg = redact_pii(user_msg)
    scope = check_scope(clean_msg)
    if not scope.allowed:
        state.phase_status = "collecting"
        state.response_to_user = OFF_TOPIC_RESPONSES.get(lang, OFF_TOPIC_RESPONSES["en"])
        state.phase_turn_count += 1
        state.total_turn_count += 1
        state.messages.append({"role": "user", "content": user_msg})
        state.messages.append({"role": "assistant", "content": state.response_to_user})
        return state

    # ── 2. Handle confirmation response ─────────────────────────────────
    if state.pending_confirmation:
        confirmed = await detect_confirmation(user_msg)
        state.pending_confirmation = False
        if confirmed:
            state.user_confirmed = True
            state.phase_status = "exit_ready"
            state.response_to_user = ""
            for k in state.extractions:
                state.extractions[k].confirmed = True
            state.messages.append({"role": "user", "content": user_msg})
            return state
        else:
            state.user_confirmed = False
            state.phase_status = "collecting"
            state.messages.append({"role": "user", "content": user_msg})
            correction_msg = (
                "Koi baat nahi! Bataiye kya change karna hai?"
                if lang == "hi" else
                "No problem! What would you like to change?"
            )
            state.response_to_user = correction_msg
            state.messages.append({"role": "assistant", "content": correction_msg})
            state.phase_turn_count += 1
            state.total_turn_count += 1
            return state

    # ── 3. Extract structured data from user message ────────────────────
    extraction_specs = [s for s in policy.extractions if s.key not in state.extractions]

    if extraction_specs:
        schema = build_extraction_schema(policy.extractions, state.extractions)
        if schema["properties"]:
            extraction_messages = build_extraction_prompt(
                user_message=clean_msg,
                conversation_history=state.messages,
                specs=policy.extractions,
                already_extracted=state.extractions,
            )
            try:
                raw_extractions = await llm.structured_output(
                    messages=extraction_messages,
                    schema=schema,
                    schema_name=f"{policy.policy_id}_extraction",
                )
                state.extractions = merge_extractions(
                    state.extractions,
                    raw_extractions,
                    policy.extractions,
                    state.total_turn_count,
                )
                log.info(
                    "extraction.complete",
                    phase=state.active_phase_id,
                    extracted=list(state.extractions.keys()),
                )
            except Exception as e:
                log.error("extraction.failed", error=str(e))

    # ── 4. Check exit condition ─────────────────────────────────────────
    missing = get_missing_required(policy.extractions, state.extractions)

    if not missing:
        if policy.exit_action.type == "summarize_and_confirm":
            summary = _render_confirmation(policy, state.extractions, lang)
            state.pending_confirmation = True
            state.phase_status = "collecting"
            state.response_to_user = summary
            state.messages.append({"role": "user", "content": user_msg})
            state.messages.append({"role": "assistant", "content": summary})
            state.phase_turn_count += 1
            state.total_turn_count += 1
            return state

        elif policy.exit_action.type == "silent_advance":
            state.phase_status = "exit_ready"
            state.response_to_user = ""
            state.messages.append({"role": "user", "content": user_msg})
            return state

        elif policy.exit_action.type == "tool_gate":
            state.phase_status = "exit_ready"
            state.response_to_user = ""
            state.messages.append({"role": "user", "content": user_msg})
            return state

    # ── 5. If phase has tools and they haven't been called yet, invoke ──
    already_called = {tr.tool for tr in state.tool_results if tr.phase == state.active_phase_id}
    uncalled_tools = [t for t in policy.allowed_tools if t not in already_called]
    if uncalled_tools and not missing:
        tool_response = await _invoke_tools(policy, state, llm, lang)
        if tool_response:
            state.response_to_user = tool_response
            state.messages.append({"role": "user", "content": user_msg})
            state.messages.append({"role": "assistant", "content": tool_response})
            state.phase_turn_count += 1
            state.total_turn_count += 1
            return state

    # ── 6. Generate next conversational turn ────────────────────────────
    response = await _generate_response(
        policy=policy,
        extractions=state.extractions,
        missing=missing,
        messages=state.messages + [{"role": "user", "content": user_msg}],
        language=lang,
        turn_count=state.phase_turn_count,
        llm=llm,
    )

    # ── 7. Outbound guardrails ──────────────────────────────────────────
    response, violations = enforce_outbound_rules(response, policy.rules)
    if violations:
        log.warning("guardrail.outbound_violations", violations=violations)
        response = await _generate_response(
            policy=policy,
            extractions=state.extractions,
            missing=missing,
            messages=state.messages + [{"role": "user", "content": user_msg}],
            language=lang,
            turn_count=state.phase_turn_count,
            llm=llm,
            retry_hint=f"Your previous response violated these rules: {violations}. Fix them.",
        )

    state.phase_status = "collecting"
    state.response_to_user = response
    state.messages.append({"role": "user", "content": user_msg})
    state.messages.append({"role": "assistant", "content": response})
    state.phase_turn_count += 1
    state.total_turn_count += 1

    if state.phase_turn_count >= policy.max_turns:
        state.phase_status = "escalate"

    return state


async def run_phase_with_tools(
    state: ConversationState,
    config_store: ConfigStore,
    llm: LLMProvider,
) -> ConversationState:
    """Run a phase that primarily calls tools (like product_recommendation)."""
    workflow = config_store.get_workflow(state.workflow_id)
    phase_cfg = workflow.get_phase(state.active_phase_id)
    if not phase_cfg:
        state.phase_status = "error"
        return state

    policy = config_store.get_policy(phase_cfg.policy_id)
    lang = state.language

    if policy.allowed_tools:
        tool_response = await _invoke_tools(policy, state, llm, lang)
        if tool_response:
            state.response_to_user = tool_response
            state.messages.append({"role": "assistant", "content": tool_response})
            state.phase_status = "collecting"
            state.phase_turn_count += 1
            state.total_turn_count += 1
            return state

    state.phase_status = "exit_ready"
    return state


# ── Private helpers ─────────────────────────────────────────────────────────

async def _invoke_tools(
    policy: PhasePolicy,
    state: ConversationState,
    llm: LLMProvider,
    lang: str,
) -> str | None:
    """Invoke allowed tools via the tool registry and generate a response."""

    for tool_code in policy.allowed_tools:
        if not tool_registry.has(tool_code):
            log.warning("tool.not_found", tool=tool_code)
            continue

        tool = tool_registry.get(tool_code)

        # Build extraction values dict for the tool context
        extraction_values = {k: v.value for k, v in state.extractions.items()}

        # Check required extractions are present
        missing_required = [r for r in tool.required_extractions if r not in extraction_values]
        if missing_required:
            log.debug("tool.missing_extractions", tool=tool_code, missing=missing_required)
            continue

        context = ToolContext(
            session_id=state.session_id,
            phase_id=state.active_phase_id,
            extractions=extraction_values,
            language=lang,
            turn=state.total_turn_count,
        )

        result = await tool.execute(context)

        state.tool_results.append(ToolResultRecord(
            tool=tool_code,
            result=result.data,
            phase=state.active_phase_id,
            turn=state.total_turn_count,
        ))

        # Generate natural language response from tool result
        data = result.data
        product_name = data.get("product_name_hi" if lang == "hi" else "product_name_en", "")
        why_suitable = data.get("why_suitable_hi" if lang == "hi" else "why_suitable_en", "")

        prompt = (
            f"You are a friendly loan advisor talking to a small Indian business owner in {'Hindi/Hinglish' if lang == 'hi' else 'English'}.\n\n"
            f"You just analyzed their situation and found the best loan product for them.\n\n"
            f"Tool result:\n"
            f"- Product: {product_name}\n"
            f"- Why suitable: {why_suitable}\n"
            f"- Rate range: {data.get('typical_rate_range', '')}\n"
            f"- Typical tenure: {data.get('typical_tenure', '')}\n\n"
            f"Present this recommendation conversationally. Don't use jargon. "
            f"Explain simply why this suits their situation. "
            f"End by asking if they'd like to proceed with this.\n"
            f"Keep it under 150 words. One question only at the end."
        )

        response = await llm.chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
        )
        return response

    return None


def _render_confirmation(
    policy: PhasePolicy,
    extractions: dict[str, ExtractionValue],
    lang: str,
) -> str:
    """Render the exit confirmation template with extracted values."""
    template = policy.exit_action.confirmation_template
    if not template:
        return "Is this correct? / Kya yeh sahi hai?"

    text = template.get(lang, template.get("hi", template.get("en", "")))

    display_maps = {
        "funding_trigger": {
            "purchase_order": "PO / order fulfill karna" if lang == "hi" else "Purchase order fulfillment",
            "inventory_restock": "stock kharidna" if lang == "hi" else "Inventory restocking",
            "receivable_delay": "customer payments pending" if lang == "hi" else "Delayed customer payments",
            "gst_or_tax": "GST / tax payment" if lang == "hi" else "Tax/GST payment",
            "equipment": "machine / equipment" if lang == "hi" else "Equipment purchase",
            "general_working_capital": "working capital" if lang == "hi" else "Working capital",
        },
        "urgency_timeline": {
            "within_week": "is hafte" if lang == "hi" else "this week",
            "within_month": "is mahine" if lang == "hi" else "this month",
            "within_quarter": "2-3 mahine mein" if lang == "hi" else "in 2-3 months",
            "flexible": "koi jaldi nahi" if lang == "hi" else "no rush",
        },
    }

    for key, ev in extractions.items():
        placeholder = "{" + key + "}"
        if placeholder in text:
            display = ev.value
            if key in display_maps and ev.value in display_maps[key]:
                display = display_maps[key][ev.value]
            elif key == "approximate_amount":
                amt = ev.value
                if amt >= 10000000:
                    display = f"{amt / 10000000:.1f} crore"
                elif amt >= 100000:
                    display = f"{amt / 100000:.1f} lakh"
                else:
                    display = f"{amt:,}"
            text = text.replace(placeholder, str(display))

    return text


async def _generate_response(
    policy: PhasePolicy,
    extractions: dict[str, ExtractionValue],
    missing: list,
    messages: list[dict[str, str]],
    language: str,
    turn_count: int,
    llm: LLMProvider,
    retry_hint: str = "",
) -> str:
    """Generate the agent's next conversational message via LLM."""

    extracted_info = ""
    if extractions:
        items = [f"- {k}: {v.value}" for k, v in extractions.items()]
        extracted_info = "\nInformation gathered so far:\n" + "\n".join(items)

    missing_info = ""
    if missing:
        for spec in missing:
            hint = ""
            if spec.if_missing_after_turns and turn_count >= spec.if_missing_after_turns:
                hint = " (EXPLICITLY ASK FOR THIS NOW — user hasn't mentioned it)"
            missing_info += f"\n- {spec.key}: {spec.description}{hint}"

    rules_text = "\n".join(f"- {r.description}" for r in policy.rules if r.enforcement == "hard")

    system = (
        f"{policy.persona}\n\n"
        f"OBJECTIVE: {policy.objective}\n\n"
        f"LANGUAGE: Respond in {'Hindi/Hinglish' if language == 'hi' else 'English'}.\n"
        f"{extracted_info}\n\n"
        f"Still need to find out:{missing_info}\n\n"
        f"STRICT RULES (never violate):\n{rules_text}\n"
    )

    if retry_hint:
        system += f"\nIMPORTANT: {retry_hint}\n"

    context_messages = [{"role": "system", "content": system}]
    context_messages.extend(messages[-8:])

    response = await llm.chat(
        messages=context_messages,
        temperature=0.4,
        max_tokens=1024,
    )
    return response
