"""Base MCP tool registration helpers."""

from __future__ import annotations

from typing import Any, Callable, Coroutine

from mcp.server import Server

# Global MCP server instance
mcp_app = Server("neonagent-tools")

# Type alias for tool functions
ToolFunc = Callable[..., Coroutine[Any, Any, Any]]

# Simple registry for tool functions (used by both MCP and orchestrator)
_TOOLS: dict[str, ToolFunc] = {}


def tool(name: str) -> Callable[[ToolFunc], ToolFunc]:
    """Decorator to register a tool function."""
    def decorator(func: ToolFunc) -> ToolFunc:
        _TOOLS[name] = func
        return func
    return decorator


def get_all_tools() -> dict[str, ToolFunc]:
    return dict(_TOOLS)
