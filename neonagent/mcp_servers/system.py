"""System tools – info, processes, shell, shutdown, restart.

High-risk tools require explicit user confirmation (enforced by policies).
"""

from __future__ import annotations

import asyncio
import os
import platform
import subprocess
import sys
from typing import Any

import structlog

from neonagent.core.settings import settings
from neonagent.mcp_servers.base import tool

log = structlog.get_logger(__name__)
_IS_WINDOWS = platform.system() == "Windows"


@tool("get_system_info")
async def get_system_info() -> dict[str, Any]:
    """Return basic system information."""
    return {
        "status": "ok",
        "os": platform.system(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "hostname": platform.node(),
        "python": sys.version,
        "cpu_count": os.cpu_count(),
    }


@tool("get_running_processes")
async def get_running_processes(limit: int = 50) -> dict[str, Any]:
    """List running processes (name + PID)."""
    loop = asyncio.get_running_loop()

    def _list() -> dict[str, Any]:
        if _IS_WINDOWS:
            result = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            lines = result.stdout.strip().split("\n")[:limit]
            procs = []
            for line in lines:
                parts = line.strip().strip('"').split('","')
                if len(parts) >= 2:
                    procs.append({"name": parts[0], "pid": parts[1]})
        else:
            result = subprocess.run(
                ["ps", "aux", "--sort=-%mem"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            lines = result.stdout.strip().split("\n")[1 : limit + 1]
            procs = []
            for line in lines:
                parts = line.split(None, 10)
                if len(parts) >= 11:
                    procs.append({"pid": parts[1], "name": parts[10][:60]})
        return {"status": "ok", "processes": procs}

    return await loop.run_in_executor(None, _list)


@tool("kill_process")
async def kill_process(name: str | None = None, pid: int | None = None) -> dict[str, Any]:
    """Kill a process by name or PID (medium-risk, confirmation required)."""
    loop = asyncio.get_running_loop()

    def _kill() -> dict[str, Any]:
        if _IS_WINDOWS:
            cmd = ["taskkill", "/F"]
            if pid:
                cmd += ["/PID", str(pid)]
            elif name:
                cmd += ["/IM", name]
            else:
                return {"status": "error", "reason": "Provide name or pid"}
        else:
            if pid:
                cmd = ["kill", "-9", str(pid)]
            elif name:
                cmd = ["pkill", "-f", name]
            else:
                return {"status": "error", "reason": "Provide name or pid"}

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return {"status": "ok", "output": result.stdout.strip(), "stderr": result.stderr.strip()}

    return await loop.run_in_executor(None, _kill)


@tool("run_shell")
async def run_shell(command: str) -> dict[str, Any]:
    """Run a shell command (HIGH-RISK, confirmation required).

    The command is length-limited and pattern-checked by the policy layer.
    """
    if len(command) > settings.max_shell_cmd_len:
        return {"status": "error", "reason": f"Command exceeds {settings.max_shell_cmd_len} chars"}

    loop = asyncio.get_running_loop()

    def _run() -> dict[str, Any]:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=os.path.expanduser("~"),
        )
        return {
            "status": "ok",
            "returncode": result.returncode,
            "stdout": result.stdout[:5000],
            "stderr": result.stderr[:2000],
        }

    return await loop.run_in_executor(None, _run)


@tool("shutdown")
async def shutdown() -> dict[str, Any]:
    """Shutdown the PC (HIGH-RISK, confirmation required)."""
    loop = asyncio.get_running_loop()

    def _shutdown() -> dict[str, Any]:
        if _IS_WINDOWS:
            subprocess.run(["shutdown", "/s", "/t", "5"], capture_output=True)
        else:
            subprocess.run(["shutdown", "-h", "now"], capture_output=True)
        return {"status": "ok", "action": "shutdown scheduled"}

    return await loop.run_in_executor(None, _shutdown)


@tool("restart")
async def restart() -> dict[str, Any]:
    """Restart the PC (HIGH-RISK, confirmation required)."""
    loop = asyncio.get_running_loop()

    def _restart() -> dict[str, Any]:
        if _IS_WINDOWS:
            subprocess.run(["shutdown", "/r", "/t", "5"], capture_output=True)
        else:
            subprocess.run(["shutdown", "-r", "now"], capture_output=True)
        return {"status": "ok", "action": "restart scheduled"}

    return await loop.run_in_executor(None, _restart)
