"""Dynamic Pydantic model builder for structured extraction from conversation."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, create_model

from agent.core.models import ExtractionSpec, ExtractionValue


def build_extraction_schema(
    specs: list[ExtractionSpec],
    already_extracted: dict[str, ExtractionValue],
) -> dict[str, Any]:
    """Build a JSON schema for the LLM's structured output.

    Only includes fields that haven't been extracted yet.
    Returns a JSON Schema dict (not a Pydantic model) because
    Sarvam's json_schema response_format takes raw schema.
    """
    properties: dict[str, Any] = {}
    required_fields: list[str] = []

    for spec in specs:
        if spec.key in already_extracted:
            continue

        prop: dict[str, Any] = {"description": spec.description}

        if spec.type == "enum" and spec.values:
            value_ids = [v.id for v in spec.values]
            prop["type"] = "string"
            prop["enum"] = value_ids + ["__not_mentioned__"]
        elif spec.type == "currency_inr":
            prop["type"] = "integer"
            prop["description"] += " (amount in INR, 0 if not mentioned)"
        elif spec.type == "integer":
            prop["type"] = "integer"
            prop["description"] += " (0 if not mentioned)"
        elif spec.type == "boolean":
            prop["type"] = "boolean"
            prop["description"] += " (false if not mentioned or unclear)"
        else:
            prop["type"] = "string"
            prop["description"] += " (empty string if not mentioned)"

        properties[spec.key] = prop
        required_fields.append(spec.key)

    schema = {
        "type": "object",
        "properties": properties,
        "required": required_fields,
        "additionalProperties": False,
    }
    return schema


def build_extraction_prompt(
    user_message: str,
    conversation_history: list[dict[str, str]],
    specs: list[ExtractionSpec],
    already_extracted: dict[str, ExtractionValue],
) -> list[dict[str, str]]:
    """Build the messages list for the extraction LLM call."""

    spec_descriptions = []
    for spec in specs:
        if spec.key in already_extracted:
            continue
        desc = f"- {spec.key}: {spec.description}"
        if spec.extraction_hint:
            desc += f"\n  Hint: {spec.extraction_hint}"
        if spec.type == "enum" and spec.values:
            opts = ", ".join(f'"{v.id}"' for v in spec.values)
            desc += f"\n  Valid values: {opts}, or \"__not_mentioned__\" if not found"
        spec_descriptions.append(desc)

    already_info = ""
    if already_extracted:
        items = [f"- {k}: {v.value}" for k, v in already_extracted.items()]
        already_info = "\n\nAlready extracted (DO NOT re-extract these):\n" + "\n".join(items)

    system = (
        "You are an extraction engine. Given a conversation between a loan advisor and "
        "an Indian MSME owner, extract structured data from the LATEST user message.\n\n"
        "Fields to extract:\n"
        + "\n".join(spec_descriptions)
        + already_info
        + "\n\nRules:\n"
        "- Only extract from what the user ACTUALLY said. Never guess or assume.\n"
        "- For enum fields, use \"__not_mentioned__\" if the user didn't mention it.\n"
        "- For currency, convert to INR integer (lakh=100000, crore=10000000, k/hazar=1000). Use 0 if not mentioned.\n"
        "- For text fields, use empty string if not mentioned.\n"
        "- For boolean fields, use false if not mentioned or unclear.\n"
        "- If user gives a range like '2-3 lakh', use the midpoint (250000).\n"
    )

    messages = [{"role": "system", "content": system}]

    for msg in conversation_history[-6:]:
        messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append({"role": "user", "content": user_message})

    return messages


def merge_extractions(
    existing: dict[str, ExtractionValue],
    new_data: dict[str, Any],
    specs: list[ExtractionSpec],
    turn: int,
) -> dict[str, ExtractionValue]:
    """Merge newly extracted values into existing extractions.

    Ignores sentinel values (__not_mentioned__, 0 for currency, empty string).
    """
    merged = dict(existing)

    for spec in specs:
        key = spec.key
        if key not in new_data or key in existing:
            continue

        value = new_data[key]

        if value == "__not_mentioned__":
            continue
        if spec.type == "currency_inr" and value == 0:
            continue
        if spec.type == "text" and value == "":
            continue
        if spec.type == "boolean" and value is False and not existing.get(key):
            continue

        if spec.type == "currency_inr" and spec.validation:
            v = spec.validation
            if v.min and value < v.min:
                continue
            if v.max and value > v.max:
                continue

        merged[key] = ExtractionValue(value=value, confirmed=False, source_turn=turn)

    return merged


def get_missing_required(
    specs: list[ExtractionSpec],
    extractions: dict[str, ExtractionValue],
) -> list[ExtractionSpec]:
    """Return list of required extraction specs that are still missing."""
    return [s for s in specs if s.required and s.key not in extractions]
