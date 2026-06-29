"""LLM provider protocol — the contract that all LLM backends must satisfy."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """Abstract interface for LLM providers.

    SarvamClient implements this. Future providers (OpenAI, Anthropic, etc.)
    would also implement this protocol, enabling FallbackProvider to wrap them.
    """

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 1024,
        **kwargs: Any,
    ) -> str: ...

    async def structured_output(
        self,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        schema_name: str = "extraction",
        **kwargs: Any,
    ) -> dict[str, Any]: ...

    async def close(self) -> None: ...
