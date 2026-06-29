"""Sarvam AI client — thin async wrapper for chat completions with structured output.

Key quirk: sarvam-105b is a reasoning model. It produces `reasoning_content`
before `content`. This eats into max_tokens, so we need generous limits.
For simple response generation we disable reasoning (reasoning_effort=null)
to save tokens. For extraction we keep reasoning on for accuracy.
"""
from __future__ import annotations

import json
from typing import Any

import httpx
import structlog

log = structlog.get_logger(__name__)

SARVAM_BASE_URL = "https://api.sarvam.ai"


class SarvamClient:
    """Async client for Sarvam AI chat completions API."""

    def __init__(self, api_key: str, model: str = "sarvam-105b") -> None:
        self._api_key = api_key
        self._model = model
        self._http = httpx.AsyncClient(
            base_url=SARVAM_BASE_URL,
            headers={"api-subscription-key": api_key},
            timeout=90.0,
        )

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 1024,
        use_reasoning: bool = False,
    ) -> str:
        """Plain text chat completion.

        By default disables reasoning to save tokens on simple generation.
        """
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if not use_reasoning:
            body["reasoning_effort"] = None

        resp = await self._http.post("/v1/chat/completions", json=body)
        resp.raise_for_status()
        data = resp.json()
        msg = data["choices"][0]["message"]
        content = msg.get("content")
        if content:
            return content
        reasoning = msg.get("reasoning_content", "")
        if reasoning:
            log.warning("sarvam.chat.no_content_only_reasoning", tokens=data.get("usage", {}).get("total_tokens"))
        return content or ""

    async def structured_output(
        self,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        schema_name: str = "extraction",
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        """Chat completion with json_schema response format.

        Uses reasoning (default for 105b) for better extraction accuracy.
        Needs high max_tokens because reasoning chain + JSON output.
        """
        body = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                },
            },
        }
        log.debug("sarvam.structured_output", schema_name=schema_name)
        resp = await self._http.post("/v1/chat/completions", json=body)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"].get("content")
        if not content:
            log.error(
                "sarvam.structured_output.no_content",
                finish_reason=data["choices"][0].get("finish_reason"),
                tokens=data.get("usage", {}).get("total_tokens"),
            )
            raise RuntimeError("Sarvam returned no content — likely ran out of tokens on reasoning")
        return json.loads(content)

    async def close(self) -> None:
        await self._http.aclose()
