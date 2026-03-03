"""Unit tests for the audit database."""

from __future__ import annotations

import os

import pytest
import pytest_asyncio

from neonagent.core.schemas import AuditRecord
from neonagent.storage.database import AuditStore


@pytest_asyncio.fixture
async def store() -> AuditStore:
    """Create a temporary audit store on D: drive (C: may be full)."""
    import uuid
    db_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
    path = os.path.join(db_dir, f"_test_{uuid.uuid4().hex[:8]}.db")
    s = AuditStore(db_path=path)
    await s.init_db()
    yield s
    try:
        os.unlink(path)
    except OSError:
        pass


class TestAuditStore:
    """Tests for persistent audit logging."""

    @pytest.mark.asyncio
    async def test_log_and_retrieve(self, store: AuditStore) -> None:
        record = AuditRecord(
            trace_id="trace-001",
            tool_name="get_system_info",
            arguments={},
            result={"os": "Windows"},
        )
        await store.log_tool_call(record)

        rows = await store.get_audit_log(trace_id="trace-001")
        assert len(rows) == 1
        assert rows[0]["tool_name"] == "get_system_info"

    @pytest.mark.asyncio
    async def test_multiple_records(self, store: AuditStore) -> None:
        for i in range(5):
            record = AuditRecord(
                trace_id="trace-002",
                tool_name=f"tool_{i}",
                arguments={"i": i},
            )
            await store.log_tool_call(record)

        rows = await store.get_audit_log(trace_id="trace-002")
        assert len(rows) == 5

    @pytest.mark.asyncio
    async def test_limit(self, store: AuditStore) -> None:
        for i in range(10):
            record = AuditRecord(
                trace_id="trace-003",
                tool_name=f"tool_{i}",
                arguments={},
            )
            await store.log_tool_call(record)

        rows = await store.get_audit_log(limit=3)
        assert len(rows) == 3
