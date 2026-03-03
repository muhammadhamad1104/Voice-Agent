"""Integration test: full API chat endpoint with dry-run mode."""

from __future__ import annotations

import os

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Force dry-run BEFORE importing the app
os.environ["DRY_RUN"] = "true"
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["GROQ_API_KEY"] = "test-key"


@pytest_asyncio.fixture
async def client():
    """Create a test HTTP client bound to the FastAPI app."""
    # Import here so env vars are set first
    from neonagent.api import _audit_store, app

    # Ensure database tables exist (startup event not auto-triggered in test)
    await _audit_store.init_db()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.mark.integration
class TestChatAPI:
    """Integration tests for /v1/chat."""

    @pytest.mark.asyncio
    async def test_health(self, client: AsyncClient) -> None:
        resp = await client.get("/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"

    @pytest.mark.asyncio
    async def test_list_tools(self, client: AsyncClient) -> None:
        resp = await client.get("/v1/tools")
        assert resp.status_code == 200
        data = resp.json()
        assert "open_application" in data["tools"]
        assert "run_shell" in data["tools"]

    @pytest.mark.asyncio
    async def test_audit_empty(self, client: AsyncClient) -> None:
        resp = await client.get("/v1/audit")
        assert resp.status_code == 200
