"""Tool protocol and data types for the tool system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class ToolContext:
    """Context passed to every tool invocation."""
    session_id: str
    phase_id: str
    extractions: dict[str, Any]
    language: str
    turn: int


@dataclass
class ToolResult:
    """Standardized tool output."""
    tool_name: str
    success: bool
    data: dict[str, Any]
    display_hint: str = ""


@runtime_checkable
class ToolProtocol(Protocol):
    """Every tool must implement this protocol."""
    code: str
    description: str
    required_extractions: list[str]

    async def execute(self, context: ToolContext) -> ToolResult: ...
