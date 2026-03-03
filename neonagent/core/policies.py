"""Safety policies – allowlisting, risk classification, and confirmation gates.

Design principles:
  • Fail-closed: unknown tools are DENIED.
  • High-risk actions require explicit user confirmation.
  • Shell commands are length-capped and pattern-checked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from neonagent.core.schemas import RiskLevel, ToolCallRequest

# ── Blocked patterns (refuse outright) ───────────────────────────────────────

_BLOCKED_SHELL_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"rm\s+-rf\s+/", re.I),               # destructive root wipe
    re.compile(r"format\s+[a-z]:", re.I),              # format drive
    re.compile(r":(){ :\|:& };:", re.I),               # fork bomb
    re.compile(r"mkpasswd|mimikatz|lazagne", re.I),    # credential tools
    re.compile(r"keylog|screen.?capture.*stealth", re.I),
    re.compile(r"net\s+user\s+.*\/add", re.I),        # create OS user
    re.compile(r"reg\s+(add|delete).*\\Run", re.I),    # persistence via registry
    re.compile(r"schtasks\s+/create", re.I),           # scheduled task creation
    re.compile(r"powershell.*-enc", re.I),             # encoded PS commands
    re.compile(r"Invoke-WebRequest.*\|\s*iex", re.I),  # download-and-exec
]


# ── Allowlisted tools ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class ToolPolicy:
    """Defines constraints for a single tool."""

    name: str
    risk_level: RiskLevel = RiskLevel.LOW
    requires_confirmation: bool = False
    max_arg_length: int = 2000
    description: str = ""


# Master allowlist – only these tools can be invoked.
_TOOL_REGISTRY: dict[str, ToolPolicy] = {}


def register_tool(policy: ToolPolicy) -> None:
    """Register a tool in the allowlist."""
    _TOOL_REGISTRY[policy.name] = policy


def get_tool_policy(name: str) -> ToolPolicy | None:
    return _TOOL_REGISTRY.get(name)


def list_allowed_tools() -> list[str]:
    return list(_TOOL_REGISTRY.keys())


# ── Pre-register built-in tools ─────────────────────────────────────────────

_BUILTIN_TOOLS = [
    ToolPolicy(
        "open_application", RiskLevel.LOW, False, 500,
        "Open an installed application by name",
    ),
    ToolPolicy("close_application", RiskLevel.LOW, False, 500, "Close a running application"),
    ToolPolicy("set_volume", RiskLevel.LOW, False, 100, "Set system volume 0-100"),
    ToolPolicy("type_text", RiskLevel.LOW, False, 2000, "Type text at current cursor"),
    ToolPolicy("press_keys", RiskLevel.LOW, False, 200, "Press a keyboard shortcut"),
    ToolPolicy("read_file", RiskLevel.LOW, False, 1000, "Read a file's contents"),
    ToolPolicy("write_file", RiskLevel.MEDIUM, True, 5000, "Write content to a file"),
    ToolPolicy("list_directory", RiskLevel.LOW, False, 1000, "List directory contents"),
    ToolPolicy("delete_file", RiskLevel.HIGH, True, 1000, "Delete a file (requires confirmation)"),
    ToolPolicy("move_file", RiskLevel.MEDIUM, True, 2000, "Move / rename a file"),
    ToolPolicy("create_directory", RiskLevel.LOW, False, 1000, "Create a directory"),
    ToolPolicy("open_url", RiskLevel.LOW, False, 2000, "Open URL in default browser"),
    ToolPolicy("search_web", RiskLevel.LOW, False, 500, "Search the web"),
    ToolPolicy("screenshot", RiskLevel.LOW, False, 100, "Take a screenshot"),
    ToolPolicy(
        "run_shell", RiskLevel.HIGH, True, 500,
        "Run a shell command (confirmation required)",
    ),
    ToolPolicy("shutdown", RiskLevel.HIGH, True, 50, "Shutdown the PC"),
    ToolPolicy("restart", RiskLevel.HIGH, True, 50, "Restart the PC"),
    ToolPolicy("lock_screen", RiskLevel.LOW, False, 10, "Lock the screen"),
    ToolPolicy("get_system_info", RiskLevel.LOW, False, 100, "Get system information"),
    ToolPolicy("get_running_processes", RiskLevel.LOW, False, 100, "List running processes"),
    ToolPolicy("kill_process", RiskLevel.MEDIUM, True, 200, "Kill a process by name/PID"),
]

for _t in _BUILTIN_TOOLS:
    register_tool(_t)


# ── Policy checker ───────────────────────────────────────────────────────────

@dataclass
class PolicyVerdict:
    allowed: bool
    reason: str = ""
    requires_confirmation: bool = False
    risk_level: RiskLevel = RiskLevel.LOW


def check_tool_call(req: ToolCallRequest) -> PolicyVerdict:
    """Evaluate a proposed tool call against safety policies."""

    policy = get_tool_policy(req.tool_name)

    # 1. Unknown tool → DENY
    if policy is None:
        return PolicyVerdict(
            allowed=False,
            reason=f"Tool '{req.tool_name}' is not in the allowlist.",
        )

    # 2. Argument length cap
    for key, val in req.arguments.items():
        if isinstance(val, str) and len(val) > policy.max_arg_length:
            return PolicyVerdict(
                allowed=False,
                reason=f"Argument '{key}' exceeds max length ({policy.max_arg_length}).",
            )

    # 3. Shell command special checks
    if req.tool_name == "run_shell":
        cmd = req.arguments.get("command", "")
        for pattern in _BLOCKED_SHELL_PATTERNS:
            if pattern.search(cmd):
                return PolicyVerdict(
                    allowed=False,
                    reason=f"Shell command blocked by safety pattern: {pattern.pattern}",
                )

    return PolicyVerdict(
        allowed=True,
        requires_confirmation=policy.requires_confirmation,
        risk_level=policy.risk_level,
    )
