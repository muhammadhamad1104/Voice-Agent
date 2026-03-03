"""Unit tests for Pydantic schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from neonagent.core.schemas import (
    AuditRecord,
    ConversationState,
    Message,
    PlannerOutput,
    RiskLevel,
    ToolCallRequest,
)


class TestPlannerOutput:
    """Tests for PlannerOutput schema validation (fail-closed)."""

    def test_valid_plan(self) -> None:
        data = {
            "intent": "Open notepad",
            "steps": [
                {"tool_name": "open_application", "arguments": {"name": "notepad.exe"}}
            ],
            "reasoning": "User wants to open notepad.",
        }
        plan = PlannerOutput.model_validate(data)
        assert plan.intent == "Open notepad"
        assert len(plan.steps) == 1
        assert plan.steps[0].tool_name == "open_application"

    def test_empty_steps_rejected(self) -> None:
        data = {"intent": "Do nothing", "steps": []}
        with pytest.raises(ValidationError):
            PlannerOutput.model_validate(data)

    def test_missing_intent_rejected(self) -> None:
        data = {
            "steps": [{"tool_name": "get_system_info", "arguments": {}}],
        }
        with pytest.raises(ValidationError):
            PlannerOutput.model_validate(data)

    def test_missing_tool_name_rejected(self) -> None:
        data = {
            "intent": "Test",
            "steps": [{"arguments": {"a": 1}}],
        }
        with pytest.raises(ValidationError):
            PlannerOutput.model_validate(data)

    def test_risk_levels(self) -> None:
        step = ToolCallRequest(
            tool_name="run_shell",
            arguments={"command": "echo hi"},
            risk_level=RiskLevel.HIGH,
            requires_confirmation=True,
        )
        assert step.risk_level == RiskLevel.HIGH
        assert step.requires_confirmation

    def test_trace_id_auto_generated(self) -> None:
        plan = PlannerOutput(intent="test", steps=[ToolCallRequest(tool_name="x")])
        assert plan.trace_id  # should not be empty


class TestAuditRecord:
    """Tests for AuditRecord schema."""

    def test_serialization_roundtrip(self) -> None:
        record = AuditRecord(
            trace_id="abc123",
            tool_name="read_file",
            arguments={"path": "/tmp/x"},
            result={"content": "hello"},
        )
        data = record.model_dump()
        restored = AuditRecord.model_validate(data)
        assert restored.tool_name == "read_file"
        assert restored.trace_id == "abc123"

    def test_defaults(self) -> None:
        record = AuditRecord(trace_id="t", tool_name="t")
        assert record.risk_level == RiskLevel.LOW
        assert record.dry_run is False
        assert record.confirmed_by_user is False


class TestConversationState:
    """Tests for ConversationState."""

    def test_default_state(self) -> None:
        state = ConversationState()
        assert state.trace_id
        assert state.messages == []
        assert state.is_complete is False

    def test_add_messages(self) -> None:
        state = ConversationState()
        state.messages.append(Message(role="user", content="hello"))
        state.messages.append(Message(role="assistant", content="hi"))
        assert len(state.messages) == 2
