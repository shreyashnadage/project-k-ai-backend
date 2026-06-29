"""Exception hierarchy for the agent library."""

from __future__ import annotations


class AgentError(Exception):
    """Base exception for all agent errors."""


class ConfigError(AgentError):
    """Configuration loading or validation error."""


class SessionNotFoundError(AgentError):
    """Requested session does not exist."""


class SessionCompletedError(AgentError):
    """Session has already completed its workflow."""


class LLMError(AgentError):
    """LLM provider returned an error or timed out."""


class ExtractionError(AgentError):
    """Structured extraction from LLM failed."""


class ToolNotFoundError(AgentError):
    """Requested tool is not registered."""


class ToolExecutionError(AgentError):
    """Tool execution failed."""


class ChannelError(AgentError):
    """Channel adapter send/receive failure."""


class AuthError(AgentError):
    """Authentication or authorization failure."""
