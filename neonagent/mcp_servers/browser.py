"""Browser tools – open URLs, web search."""

from __future__ import annotations

import asyncio
import webbrowser
from typing import Any
from urllib.parse import quote_plus

import structlog

from neonagent.mcp_servers.base import tool

log = structlog.get_logger(__name__)


@tool("open_url")
async def open_url(url: str) -> dict[str, Any]:
    """Open a URL in the default browser."""
    loop = asyncio.get_running_loop()

    def _open() -> dict[str, Any]:
        webbrowser.open(url)
        return {"status": "ok", "url": url}

    return await loop.run_in_executor(None, _open)


@tool("search_web")
async def search_web(query: str) -> dict[str, Any]:
    """Open a web search for the given query."""
    search_url = f"https://www.google.com/search?q={quote_plus(query)}"
    loop = asyncio.get_running_loop()

    def _search() -> dict[str, Any]:
        webbrowser.open(search_url)
        return {"status": "ok", "query": query, "url": search_url}

    return await loop.run_in_executor(None, _search)
