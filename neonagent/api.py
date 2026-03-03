"""FastAPI local service – binds to localhost only.

Provides REST endpoints for:
  • POST /v1/chat     – process a text command
  • GET  /v1/health   – health check
  • GET  /v1/audit    – retrieve audit log
  • GET  /v1/tools    – list allowed tools
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from neonagent.core.orchestrator import AgentState, agent_graph
from neonagent.core.policies import list_allowed_tools
from neonagent.core.schemas import ConversationState
from neonagent.core.settings import settings
from neonagent.storage.database import AuditStore

log = structlog.get_logger(__name__)

_audit_store = AuditStore()


# ── Lifespan ─────────────────────────────────────────────────────────────────


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Startup and shutdown logic for the FastAPI app."""
    await _audit_store.init_db()
    # Register all tool executors
    import neonagent.mcp_servers.browser  # noqa: F401

    # Import tool modules to trigger @tool decorator registration
    import neonagent.mcp_servers.desktop  # noqa: F401
    import neonagent.mcp_servers.files  # noqa: F401
    import neonagent.mcp_servers.system  # noqa: F401
    from neonagent.core.orchestrator import register_executor
    from neonagent.mcp_servers.base import get_all_tools

    for name, func in get_all_tools().items():
        register_executor(name, func)

    log.info("api_started", host=settings.host, port=settings.port)
    yield
    log.info("api_shutdown")


app = FastAPI(
    title="NeonAgent",
    version="0.1.0",
    description="Local-first voice desktop agent API (bound to localhost).",
    docs_url="/docs",
    redoc_url=None,
    lifespan=_lifespan,
)


# ── Request / Response models ────────────────────────────────────────────────


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    trace_id: str | None = None
    confirmed: bool | None = None  # for confirmation flow


class ChatResponse(BaseModel):
    trace_id: str
    response: str
    tool_calls: list[dict[str, Any]] = []
    needs_confirmation: bool = False
    pending_tool: dict[str, Any] | None = None


# ── Endpoints ────────────────────────────────────────────────────────────────


@app.post("/v1/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    """Process a user command through the agent pipeline."""
    trace_id = req.trace_id or uuid.uuid4().hex[:16]

    state: AgentState = {
        "conversation": ConversationState(trace_id=trace_id),
        "user_input": req.message,
        "plan": None,
        "pending_confirm": None,
        "tool_results": [],
        "response_text": "",
        "needs_confirmation": False,
        "confirmed": req.confirmed,
    }

    try:
        result = await agent_graph.ainvoke(state)
    except Exception as exc:
        log.error("agent_error", trace_id=trace_id, error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))

    # Persist audit records
    for record in result.get("tool_results", []):
        await _audit_store.log_tool_call(record)

    tool_calls = [
        {"tool": r.tool_name, "args": r.arguments, "result": r.result, "error": r.error}
        for r in result.get("tool_results", [])
    ]

    needs_confirm = result.get("needs_confirmation", False) and not req.confirmed
    pending = None
    if needs_confirm and result.get("pending_confirm"):
        pc = result["pending_confirm"]
        pending = {
            "tool_name": pc.tool_name,
            "arguments": pc.arguments,
            "risk_level": pc.risk_level.value,
        }

    return ChatResponse(
        trace_id=trace_id,
        response=result.get("response_text", ""),
        tool_calls=tool_calls,
        needs_confirmation=needs_confirm,
        pending_tool=pending,
    )


@app.get("/v1/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0", "dry_run": str(settings.dry_run)}


@app.get("/v1/tools")
async def tools() -> dict[str, Any]:
    return {"tools": list_allowed_tools()}


@app.get("/v1/audit")
async def audit(trace_id: str | None = None, limit: int = 50) -> dict[str, Any]:
    records = await _audit_store.get_audit_log(trace_id=trace_id, limit=limit)
    return {"records": records}
