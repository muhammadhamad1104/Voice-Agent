"""LangGraph-based orchestrator that drives the agent loop.

States:  receive → plan → (confirm?) → execute → respond → done
"""

from __future__ import annotations

from typing import Any, TypedDict

import structlog
from langgraph.graph import END, StateGraph

from neonagent.core.policies import check_tool_call
from neonagent.core.router import LLMRouter
from neonagent.core.schemas import (
    AuditRecord,
    ConversationState,
    Message,
    PlannerOutput,
    ToolCallRequest,
)
from neonagent.core.settings import settings

log = structlog.get_logger(__name__)

# ── Planner system prompt ────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are NeonAgent, a helpful local desktop assistant.  You control the user's
own PC with their explicit consent.

When the user asks you to perform an action, respond with a JSON object that
matches this schema EXACTLY (no markdown, no extra keys):

{
  "intent": "<short description of what the user wants>",
  "steps": [
    {
      "tool_name": "<allowlisted tool name>",
      "arguments": { ... },
      "risk_level": "low" | "medium" | "high"
    }
  ],
  "reasoning": "<brief chain-of-thought>"
}

Available tools: open_application, close_application, set_volume, type_text,
press_keys, read_file, write_file, list_directory, delete_file, move_file,
create_directory, open_url, search_web, screenshot, run_shell, shutdown,
restart, lock_screen, get_system_info, get_running_processes, kill_process.

Rules:
- Never propose tools that are not in the list above.
- If the user request is a simple question (no action needed), respond with
  a single step using tool_name "respond" and arguments {"text": "your answer"}.
- run_shell risk_level must always be "high".
- delete_file, shutdown, restart, kill_process are always "high".
- If you are unsure, ask for clarification. Do NOT guess destructive actions.
"""


# ── Graph state ──────────────────────────────────────────────────────────────


class AgentState(TypedDict, total=False):
    conversation: ConversationState
    user_input: str
    plan: PlannerOutput | None
    pending_confirm: ToolCallRequest | None
    tool_results: list[AuditRecord]
    response_text: str
    needs_confirmation: bool
    confirmed: bool | None


# ── Tool executor registry ───────────────────────────────────────────────────

# Maps tool_name → async callable(arguments) → result
_TOOL_EXECUTORS: dict[str, Any] = {}


def register_executor(name: str, func: Any) -> None:
    _TOOL_EXECUTORS[name] = func


async def _execute_tool(name: str, args: dict[str, Any]) -> Any:
    """Run a tool or return dry-run stub."""
    if settings.dry_run:
        return {"dry_run": True, "tool": name, "args": args}
    executor = _TOOL_EXECUTORS.get(name)
    if executor is None:
        return {"error": f"No executor registered for '{name}'"}
    return await executor(**args)


# ── Node functions ───────────────────────────────────────────────────────────


async def plan_node(state: AgentState) -> AgentState:
    """Call the LLM to produce a plan."""
    conv = state["conversation"]
    router = LLMRouter()

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in conv.messages:
        messages.append({"role": m.role, "content": m.content})
    messages.append({"role": "user", "content": state["user_input"]})

    try:
        plan = await router.plan(messages)
        plan.trace_id = conv.trace_id
    except Exception as exc:
        log.error("planner_failed", error=str(exc), trace_id=conv.trace_id)
        state["conversation"].error = f"Planning failed: {exc}"
        state["plan"] = None
        return state

    # Check for "respond" pseudo-tool (pure text answer, no action)
    if len(plan.steps) == 1 and plan.steps[0].tool_name == "respond":
        text = plan.steps[0].arguments.get("text", "")
        state["response_text"] = text
        state["plan"] = plan
        state["needs_confirmation"] = False
        return state

    # Policy check each step
    for step in plan.steps:
        verdict = check_tool_call(step)
        if not verdict.allowed:
            state["conversation"].error = f"Policy denied: {verdict.reason}"
            state["plan"] = None
            return state
        step.requires_confirmation = verdict.requires_confirmation
        step.risk_level = verdict.risk_level

    state["plan"] = plan
    # Find first step needing confirmation
    needs = any(s.requires_confirmation for s in plan.steps)
    state["needs_confirmation"] = needs
    if needs:
        state["pending_confirm"] = next(s for s in plan.steps if s.requires_confirmation)
    return state


async def execute_node(state: AgentState) -> AgentState:
    """Execute all planned tool calls sequentially."""
    plan = state.get("plan")
    conv = state["conversation"]
    results: list[AuditRecord] = []

    if plan is None:
        state["response_text"] = conv.error or "No plan produced."
        return state

    for step in plan.steps:
        if step.tool_name == "respond":
            state["response_text"] = step.arguments.get("text", "")
            continue
        try:
            result = await _execute_tool(step.tool_name, step.arguments)
            record = AuditRecord(
                trace_id=conv.trace_id,
                tool_name=step.tool_name,
                arguments=step.arguments,
                result=result,
                risk_level=step.risk_level,
                confirmed_by_user=step.requires_confirmation,
                dry_run=settings.dry_run,
            )
        except Exception as exc:
            record = AuditRecord(
                trace_id=conv.trace_id,
                tool_name=step.tool_name,
                arguments=step.arguments,
                error=str(exc),
                risk_level=step.risk_level,
                dry_run=settings.dry_run,
            )
        results.append(record)
        log.info(
            "tool_executed",
            trace_id=conv.trace_id,
            tool=step.tool_name,
            risk=step.risk_level.value,
            dry_run=settings.dry_run,
        )

    state["tool_results"] = results
    if not state.get("response_text"):
        summaries = []
        for r in results:
            if r.error:
                summaries.append(f"  ✗ {r.tool_name}: {r.error}")
            else:
                summaries.append(f"  ✓ {r.tool_name}: done")
        state["response_text"] = "Executed plan:\n" + "\n".join(summaries)
    return state


async def respond_node(state: AgentState) -> AgentState:
    """Finalise the conversation state."""
    conv = state["conversation"]
    conv.messages.append(Message(role="user", content=state["user_input"]))
    conv.messages.append(Message(role="assistant", content=state.get("response_text", "")))
    conv.results.extend(state.get("tool_results", []))
    conv.is_complete = True
    state["conversation"] = conv
    return state


# ── Routing logic ────────────────────────────────────────────────────────────


def should_execute(state: AgentState) -> str:
    if state.get("conversation", ConversationState()).error:
        return "respond"
    if state.get("needs_confirmation") and not state.get("confirmed"):
        return "await_confirm"
    return "execute"


# ── Build the graph ──────────────────────────────────────────────────────────


def build_agent_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("plan", plan_node)
    graph.add_node("execute", execute_node)
    graph.add_node("respond", respond_node)

    graph.set_entry_point("plan")
    graph.add_conditional_edges(
        "plan",
        should_execute,
        {"execute": "execute", "respond": "respond", "await_confirm": END},
    )
    graph.add_edge("execute", "respond")
    graph.add_edge("respond", END)

    return graph


# Compiled graph singleton
agent_graph = build_agent_graph().compile()
