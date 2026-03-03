"""Unit tests for LLM router."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from neonagent.core.router import LLMRouter
from neonagent.core.schemas import PlannerOutput


class TestLLMRouter:
    """Tests for provider routing (primary → fallback)."""

    @pytest.fixture
    def mock_primary(self) -> AsyncMock:
        adapter = AsyncMock()
        adapter.generate = AsyncMock(return_value="primary response")
        adapter.plan = AsyncMock(
            return_value=PlannerOutput(
                intent="test",
                steps=[{"tool_name": "get_system_info", "arguments": {}}],
            )
        )
        return adapter

    @pytest.fixture
    def mock_fallback(self) -> AsyncMock:
        adapter = AsyncMock()
        adapter.generate = AsyncMock(return_value="fallback response")
        adapter.plan = AsyncMock(
            return_value=PlannerOutput(
                intent="test fallback",
                steps=[{"tool_name": "get_system_info", "arguments": {}}],
            )
        )
        return adapter

    @pytest.mark.asyncio
    async def test_primary_used_when_available(
        self, mock_primary: AsyncMock, mock_fallback: AsyncMock
    ) -> None:
        router = LLMRouter(primary=mock_primary, fallback=mock_fallback)
        result = await router.generate([{"role": "user", "content": "hi"}])
        assert result == "primary response"
        mock_primary.generate.assert_called_once()
        mock_fallback.generate.assert_not_called()

    @pytest.mark.asyncio
    async def test_fallback_on_primary_failure(
        self, mock_primary: AsyncMock, mock_fallback: AsyncMock
    ) -> None:
        mock_primary.generate.side_effect = Exception("API error")
        router = LLMRouter(primary=mock_primary, fallback=mock_fallback)
        result = await router.generate([{"role": "user", "content": "hi"}])
        assert result == "fallback response"
        mock_fallback.generate.assert_called_once()

    @pytest.mark.asyncio
    async def test_plan_fallback(
        self, mock_primary: AsyncMock, mock_fallback: AsyncMock
    ) -> None:
        mock_primary.plan.side_effect = Exception("Plan failed")
        router = LLMRouter(primary=mock_primary, fallback=mock_fallback)
        plan = await router.plan([{"role": "user", "content": "open notepad"}])
        assert plan.intent == "test fallback"


class TestPlanParsing:
    """Tests for JSON plan parsing from LLM output."""

    @pytest.mark.asyncio
    async def test_parse_json_plan(self) -> None:
        raw_json = json.dumps({
            "intent": "Open notepad",
            "steps": [{"tool_name": "open_application", "arguments": {"name": "notepad"}}],
            "reasoning": "User said open notepad",
        })

        adapter = AsyncMock()
        adapter.generate = AsyncMock(return_value=raw_json)

        # Use the real plan method from LLMAdapter
        from neonagent.core.router import LLMAdapter

        adapter.plan = LLMAdapter.plan.__get__(adapter, type(adapter))
        plan = await adapter.plan([{"role": "user", "content": "open notepad"}])
        assert plan.intent == "Open notepad"

    @pytest.mark.asyncio
    async def test_parse_markdown_wrapped_json(self) -> None:
        raw = "```json\n" + json.dumps({
            "intent": "Test",
            "steps": [{"tool_name": "get_system_info", "arguments": {}}],
        }) + "\n```"

        adapter = AsyncMock()
        adapter.generate = AsyncMock(return_value=raw)

        from neonagent.core.router import LLMAdapter
        adapter.plan = LLMAdapter.plan.__get__(adapter, type(adapter))
        plan = await adapter.plan([])
        assert plan.intent == "Test"
