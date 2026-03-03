"""SQLite audit-log and conversation storage.

Every tool call (args + result + timestamp) is persisted here.
Uses aiosqlite for async access.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import aiosqlite
import structlog

from neonagent.core.schemas import AuditRecord
from neonagent.core.settings import settings

log = structlog.get_logger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
    id             TEXT PRIMARY KEY,
    trace_id       TEXT NOT NULL,
    tool_name      TEXT NOT NULL,
    arguments      TEXT NOT NULL,      -- JSON
    result         TEXT,               -- JSON
    error          TEXT,
    risk_level     TEXT NOT NULL,
    confirmed      INTEGER NOT NULL DEFAULT 0,
    dry_run        INTEGER NOT NULL DEFAULT 0,
    timestamp      TEXT NOT NULL       -- ISO-8601
);

CREATE INDEX IF NOT EXISTS idx_audit_trace ON audit_log(trace_id);
CREATE INDEX IF NOT EXISTS idx_audit_ts    ON audit_log(timestamp);

CREATE TABLE IF NOT EXISTS conversations (
    id             TEXT PRIMARY KEY,
    trace_id       TEXT NOT NULL,
    messages       TEXT NOT NULL,       -- JSON array
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);
"""


class AuditStore:
    """Async SQLite store for audit records and conversations."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or settings.audit_db_path

    async def init_db(self) -> None:
        """Create tables if they don't exist."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(_SCHEMA)
            await db.commit()
        log.info("audit_db_initialized", path=self.db_path)

    async def log_tool_call(self, record: AuditRecord) -> None:
        """Persist a single audit record."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT INTO audit_log
                   (id, trace_id, tool_name, arguments, result, error,
                    risk_level, confirmed, dry_run, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    record.id,
                    record.trace_id,
                    record.tool_name,
                    json.dumps(record.arguments),
                    json.dumps(record.result) if record.result is not None else None,
                    record.error,
                    record.risk_level.value,
                    int(record.confirmed_by_user),
                    int(record.dry_run),
                    record.timestamp.isoformat(),
                ),
            )
            await db.commit()

    async def get_audit_log(
        self,
        trace_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Retrieve audit records, optionally filtered by trace_id."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if trace_id:
                cursor = await db.execute(
                    "SELECT * FROM audit_log WHERE trace_id = ? ORDER BY timestamp DESC LIMIT ?",
                    (trace_id, limit),
                )
            else:
                cursor = await db.execute(
                    "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?",
                    (limit,),
                )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def save_conversation(
        self,
        conversation_id: str,
        trace_id: str,
        messages: list[dict[str, Any]],
    ) -> None:
        """Upsert a conversation."""
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """INSERT INTO conversations (id, trace_id, messages, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET
                     messages = excluded.messages,
                     updated_at = excluded.updated_at""",
                (conversation_id, trace_id, json.dumps(messages), now, now),
            )
            await db.commit()
