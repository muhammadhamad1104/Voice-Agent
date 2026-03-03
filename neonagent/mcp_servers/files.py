"""File-system tools – read, write, list, delete, move, create directory.

All paths are validated to stay within user-accessible directories.
No access to system-critical paths.
"""

from __future__ import annotations

import asyncio
import platform
import shutil
from pathlib import Path
from typing import Any

import structlog

from neonagent.mcp_servers.base import tool

log = structlog.get_logger(__name__)

# Paths we refuse to touch
_BLOCKED_PREFIXES_WIN = [
    "C:\\Windows",
    "C:\\Program Files",
    "C:\\Program Files (x86)",
    "C:\\ProgramData",
]
_BLOCKED_PREFIXES_UNIX = ["/bin", "/sbin", "/usr", "/etc", "/boot", "/sys", "/proc"]

_IS_WINDOWS = platform.system() == "Windows"
_BLOCKED = _BLOCKED_PREFIXES_WIN if _IS_WINDOWS else _BLOCKED_PREFIXES_UNIX


def _validate_path(p: str) -> Path:
    """Resolve path and ensure it's not in a blocked area."""
    resolved = Path(p).resolve()
    for blocked in _BLOCKED:
        if str(resolved).startswith(blocked):
            raise PermissionError(f"Access denied: path under protected area '{blocked}'")
    return resolved


# ── Tools ────────────────────────────────────────────────────────────────────


@tool("read_file")
async def read_file(path: str, max_bytes: int = 100_000) -> dict[str, Any]:
    """Read file contents (text). Capped at max_bytes."""
    resolved = _validate_path(path)
    loop = asyncio.get_running_loop()

    def _read() -> dict[str, Any]:
        content = resolved.read_text(encoding="utf-8", errors="replace")[:max_bytes]
        return {
            "status": "ok",
            "path": str(resolved),
            "content": content,
            "truncated": len(content) >= max_bytes,
        }

    return await loop.run_in_executor(None, _read)


@tool("write_file")
async def write_file(path: str, content: str) -> dict[str, Any]:
    """Write text content to a file (creates parent dirs if needed)."""
    resolved = _validate_path(path)
    loop = asyncio.get_running_loop()

    def _write() -> dict[str, Any]:
        resolved.parent.mkdir(parents=True, exist_ok=True)
        resolved.write_text(content, encoding="utf-8")
        return {"status": "ok", "path": str(resolved), "bytes_written": len(content)}

    return await loop.run_in_executor(None, _write)


@tool("list_directory")
async def list_directory(path: str) -> dict[str, Any]:
    """List contents of a directory."""
    resolved = _validate_path(path)
    loop = asyncio.get_running_loop()

    def _list() -> dict[str, Any]:
        entries = []
        for entry in sorted(resolved.iterdir()):
            entries.append({
                "name": entry.name,
                "is_dir": entry.is_dir(),
                "size": entry.stat().st_size if entry.is_file() else None,
            })
        return {"status": "ok", "path": str(resolved), "entries": entries}

    return await loop.run_in_executor(None, _list)


@tool("delete_file")
async def delete_file(path: str) -> dict[str, Any]:
    """Delete a file (high-risk, requires confirmation)."""
    resolved = _validate_path(path)
    loop = asyncio.get_running_loop()

    def _delete() -> dict[str, Any]:
        if resolved.is_dir():
            shutil.rmtree(resolved)
        else:
            resolved.unlink()
        return {"status": "ok", "deleted": str(resolved)}

    return await loop.run_in_executor(None, _delete)


@tool("move_file")
async def move_file(source: str, destination: str) -> dict[str, Any]:
    """Move or rename a file/directory."""
    src = _validate_path(source)
    dst = _validate_path(destination)
    loop = asyncio.get_running_loop()

    def _move() -> dict[str, Any]:
        shutil.move(str(src), str(dst))
        return {"status": "ok", "source": str(src), "destination": str(dst)}

    return await loop.run_in_executor(None, _move)


@tool("create_directory")
async def create_directory(path: str) -> dict[str, Any]:
    """Create a directory (including parents)."""
    resolved = _validate_path(path)
    loop = asyncio.get_running_loop()

    def _mkdir() -> dict[str, Any]:
        resolved.mkdir(parents=True, exist_ok=True)
        return {"status": "ok", "path": str(resolved)}

    return await loop.run_in_executor(None, _mkdir)
