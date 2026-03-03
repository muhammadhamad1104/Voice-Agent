"""LLM adapter interface with Gemini (primary) and Groq (fallback) routing.

Provider routing strategy:
  1. Try Gemini API.
  2. On failure / timeout → fall back to Groq.
  3. Both use the same abstract interface so the orchestrator is provider-agnostic.
"""

from __future__ import annotations

import abc
import json
from typing import Any

import httpx
import structlog

from neonagent.core.schemas import PlannerOutput
from neonagent.core.settings import settings

log = structlog.get_logger(__name__)

# ── Abstract adapter ─────────────────────────────────────────────────────────


class LLMAdapter(abc.ABC):
    """Uniform interface for any LLM backend."""

    @abc.abstractmethod
    async def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        """Send messages and return raw text."""

    async def plan(self, messages: list[dict[str, str]]) -> PlannerOutput:
        """Generate + parse into a validated PlannerOutput.  Fail-closed."""
        raw = await self.generate(messages)
        # Strip markdown code fences if present
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
        if text.startswith("json"):
            text = text[4:].strip()
        data = json.loads(text)
        return PlannerOutput.model_validate(data)


# ── Gemini adapter ───────────────────────────────────────────────────────────


class GeminiAdapter(LLMAdapter):
    """Google Gemini REST adapter (generateContent)."""

    BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key or settings.gemini_api_key
        self.model = model or settings.gemini_model

    async def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        url = f"{self.BASE}/{self.model}:generateContent?key={self.api_key}"
        contents = []
        for m in messages:
            role = "user" if m["role"] in ("user", "system") else "model"
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
        payload: dict[str, Any] = {"contents": contents}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


# ── Groq adapter ─────────────────────────────────────────────────────────────


class GroqAdapter(LLMAdapter):
    """Groq REST adapter (OpenAI-compatible chat completions)."""

    BASE = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        self.api_key = api_key or settings.groq_api_key
        self.model = model or settings.groq_model

    async def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {"model": self.model, "messages": messages, "temperature": 0.1}
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(self.BASE, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]


# ── Router (primary → fallback) ──────────────────────────────────────────────


class LLMRouter:
    """Try primary adapter; on failure fall back to secondary."""

    def __init__(
        self,
        primary: LLMAdapter | None = None,
        fallback: LLMAdapter | None = None,
    ) -> None:
        self.primary = primary or GeminiAdapter()
        self.fallback = fallback or GroqAdapter()

    async def generate(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        try:
            return await self.primary.generate(messages, **kwargs)
        except Exception as exc:
            log.warning("primary_llm_failed", error=str(exc), provider="gemini")
            return await self.fallback.generate(messages, **kwargs)

    async def plan(self, messages: list[dict[str, str]]) -> PlannerOutput:
        try:
            return await self.primary.plan(messages)
        except Exception as exc:
            log.warning("primary_plan_failed", error=str(exc), provider="gemini")
            return await self.fallback.plan(messages)
