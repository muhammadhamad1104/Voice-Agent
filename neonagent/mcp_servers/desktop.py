"""Desktop automation tools – application control, keyboard, volume, screenshots.

Windows-first implementation; macOS/Linux stubs are marked for future adapters.
"""

from __future__ import annotations

import asyncio
import ctypes
import os
import platform
import subprocess
from typing import Any

import structlog

from neonagent.mcp_servers.base import tool

log = structlog.get_logger(__name__)

_IS_WINDOWS = platform.system() == "Windows"


# ── Application control ─────────────────────────────────────────────────────


@tool("open_application")
async def open_application(name: str) -> dict[str, Any]:
    """Open an application by name or path."""
    loop = asyncio.get_running_loop()

    def _open() -> dict[str, Any]:
        if _IS_WINDOWS:
            os.startfile(name)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["open" if platform.system() == "Darwin" else "xdg-open", name])
        return {"status": "ok", "application": name}

    return await loop.run_in_executor(None, _open)


@tool("close_application")
async def close_application(name: str) -> dict[str, Any]:
    """Close a running application by process name."""
    loop = asyncio.get_running_loop()

    def _close() -> dict[str, Any]:
        if _IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/IM", name, "/F"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        else:
            subprocess.run(["pkill", "-f", name], capture_output=True, timeout=10)
        return {"status": "ok", "closed": name}

    return await loop.run_in_executor(None, _close)


# ── Volume ───────────────────────────────────────────────────────────────────


@tool("set_volume")
async def set_volume(level: int) -> dict[str, Any]:
    """Set system volume (0-100). Windows uses pycaw; others noop for now."""
    level = max(0, min(100, level))

    if _IS_WINDOWS:
        loop = asyncio.get_running_loop()

        def _set() -> dict[str, Any]:
            try:
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

                devices = AudioUtilities.GetSpeakers()
                iface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                volume = iface.QueryInterface(IAudioEndpointVolume)
                volume.SetMasterVolumeLevelScalar(level / 100, None)
            except ImportError:
                # Fallback: use nircmd if available
                subprocess.run(
                    ["nircmd", "setsysvolume", str(int(level / 100 * 65535))],
                    capture_output=True,
                )
            return {"status": "ok", "volume": level}

        return await loop.run_in_executor(None, _set)

    return {"status": "noop", "reason": "Volume control not implemented for this OS"}


# ── Keyboard ─────────────────────────────────────────────────────────────────


@tool("type_text")
async def type_text(text: str) -> dict[str, Any]:
    """Type text at the current cursor position using pyautogui."""
    loop = asyncio.get_running_loop()

    def _type() -> dict[str, Any]:
        import pyautogui  # type: ignore[import-untyped]
        pyautogui.typewrite(text, interval=0.02)
        return {"status": "ok", "typed_length": len(text)}

    return await loop.run_in_executor(None, _type)


@tool("press_keys")
async def press_keys(keys: str) -> dict[str, Any]:
    """Press a keyboard shortcut, e.g. 'ctrl+c', 'alt+f4'."""
    loop = asyncio.get_running_loop()

    def _press() -> dict[str, Any]:
        import pyautogui  # type: ignore[import-untyped]
        pyautogui.hotkey(*keys.split("+"))
        return {"status": "ok", "keys": keys}

    return await loop.run_in_executor(None, _press)


# ── Screenshot ───────────────────────────────────────────────────────────────


@tool("screenshot")
async def screenshot() -> dict[str, Any]:
    """Take a screenshot and return the file path."""
    import tempfile
    loop = asyncio.get_running_loop()

    def _shot() -> dict[str, Any]:
        import pyautogui  # type: ignore[import-untyped]
        img = pyautogui.screenshot()
        path = os.path.join(tempfile.gettempdir(), "neonagent_screenshot.png")
        img.save(path)
        return {"status": "ok", "path": path}

    return await loop.run_in_executor(None, _shot)


# ── Lock screen ──────────────────────────────────────────────────────────────


@tool("lock_screen")
async def lock_screen() -> dict[str, Any]:
    """Lock the workstation."""
    loop = asyncio.get_running_loop()

    def _lock() -> dict[str, Any]:
        if _IS_WINDOWS:
            ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
        elif platform.system() == "Darwin":
            subprocess.run([
                "osascript", "-e",
                'tell application "System Events" to keystroke'
                ' "q" using {command down, control down}',
            ])
        else:
            subprocess.run(["loginctl", "lock-session"])
        return {"status": "ok"}

    return await loop.run_in_executor(None, _lock)
