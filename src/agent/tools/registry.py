"""Tool registry — config-driven tool dispatch.

Modeled after the analytics engine's Registry[T] pattern.
"""

from __future__ import annotations

from agent.core.exceptions import ToolNotFoundError
from agent.tools.base import ToolProtocol


class ToolRegistry:
    """Registry that maps string codes to tool instances.

    Tools self-register via the `register` decorator.
    The executor looks up tools by code from policy.allowed_tools.
    """

    def __init__(self, name: str = "tools"):
        self._name = name
        self._tools: dict[str, ToolProtocol] = {}

    def register(self, cls: type) -> type:
        instance = cls()
        code = getattr(instance, "code", None)
        if code is None:
            raise ValueError(f"{cls.__name__} must have a 'code' attribute")
        if code in self._tools:
            raise ValueError(f"Duplicate {self._name} code: {code!r}")
        self._tools[code] = instance
        return cls

    def get(self, code: str) -> ToolProtocol:
        tool = self._tools.get(code)
        if not tool:
            raise ToolNotFoundError(f"No tool registered with code: {code!r}")
        return tool

    def has(self, code: str) -> bool:
        return code in self._tools

    def get_enabled(self, enabled_codes: list[str]) -> list[ToolProtocol]:
        return [self._tools[code] for code in enabled_codes if code in self._tools]

    def all_codes(self) -> list[str]:
        return list(self._tools.keys())


tool_registry = ToolRegistry("tools")
