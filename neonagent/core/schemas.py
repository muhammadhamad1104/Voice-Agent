"""Pydantic schemas that enforce deterministic, JSON-schema-validated planner output."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

# ── Enums ────────────────────────────────────────────────────────────────────


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ToolCategory(str, Enum):
    DESKTOP = "desktop"
    FILES = "files"
    BROWSER = "browser"
    SYSTEM = "system"


# ── Tool call schemas ────────────────────────────────────────────────────────


class ToolCallRequest(BaseModel):
    """A single tool invocation proposed by the planner."""

    tool_name: str = Field(..., description="Allowlisted tool identifier")
    arguments: dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel = RiskLevel.LOW
    requires_confirmation: bool = False


class PlannerOutput(BaseModel):
    """Validated planner response – fail-closed if schema invalid."""

    trace_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    intent: str = Field(..., description="Natural-language summary of user intent")
    steps: list[ToolCallRequest] = Field(..., min_length=1)
    reasoning: str = ""


# ── Audit record ─────────────────────────────────────────────────────────────


class AuditRecord(BaseModel):
    """Immutable log entry written after every tool execution."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    trace_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: Any = None
    error: str | None = None
    risk_level: RiskLevel = RiskLevel.LOW
    confirmed_by_user: bool = False
    dry_run: bool = False
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ── Conversation ─────────────────────────────────────────────────────────────


class Message(BaseModel):
    role: Literal["user", "assistant", "system", "tool"]
    content: str
    tool_call_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationState(BaseModel):
    """Tracks the full agent state through one request."""

    trace_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:16])
    messages: list[Message] = Field(default_factory=list)
    plan: PlannerOutput | None = None
    pending_confirmation: ToolCallRequest | None = None
    results: list[AuditRecord] = Field(default_factory=list)
    is_complete: bool = False
    error: str | None = None
