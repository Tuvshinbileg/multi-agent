"""orchestrator_graph: `agent` (chat model + tools) ⇄ `tools` (ToolNode) — docs/agent-design.md §5.1."""

from collections.abc import Awaitable, Callable, Sequence
from datetime import date
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from src.infra.agent.context import AgentContext
from src.infra.agent.nodes.agent import make_agent_node
from src.infra.agent.state import OrchestratorState
from src.infra.agent.tools import ORCHESTRATOR_TOOLS
from src.infra.agent.tools._common import call_key, tool_error

OrchestratorGraph = CompiledStateGraph[OrchestratorState, AgentContext, Any, Any]


def recursion_limit(max_tool_rounds: int) -> int:
    """agent+tools per round, the final agent step, and one step of slack (the agent node itself stops
    offering tools once the budget is used, so this is only the hard stop)."""
    return 2 * max_tool_rounds + 2


async def one_at_a_time(
    request: ToolCallRequest, execute: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]]
) -> ToolMessage | Command[Any]:
    """ToolNode runs a turn's tool calls concurrently; the request-scoped services (one unit of work each) are
    not re-entrant, so the calls take turns. Tool events still list every call of the turn up front."""
    ctx: AgentContext | None = request.runtime.context
    if ctx is None:
        return await execute(request)
    async with ctx.tool_lock:
        call = request.tool_call
        if call["name"] not in READ_ONLY_TOOLS:
            ctx.tool_cache.clear()
            return await execute(request)
        key = call_key(call["name"], call.get("args"))
        if key in ctx.tool_cache:
            # Models sometimes re-read the same data in a later round; answer from this turn's result.
            return ToolMessage(content=ctx.tool_cache[key], tool_call_id=call["id"], name=call["name"])
        result = await execute(request)
        if isinstance(result, ToolMessage) and result.status != "error":
            ctx.tool_cache[key] = result.content
        return result


# Tools with no side effects beyond the progress event (already sent once). get_statement_transactions emits
# a `focus` for the viewer, so it always runs.
READ_ONLY_TOOLS = frozenset(
    {
        "search_applications",
        "get_application",
        "get_applicant_history",
        "get_case_info",
        "get_case_statements",
        "get_assessment",
        "get_portfolio_stats",
        "calculate_dti",
    }
)


def build_orchestrator_graph(
    model: BaseChatModel,
    system_prompt: str,
    *,
    max_tool_rounds: int,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    tools: Sequence[BaseTool] = ORCHESTRATOR_TOOLS,
    today: Callable[[], date] = date.today,
    context_schema: type[AgentContext] = AgentContext,
    agent_node: str = "agent",
) -> OrchestratorGraph:
    """`context_schema` / `agent_node` are only changed by src/studio.py (LangGraph Studio): a context it can
    build by itself and a node label; chat streaming filters on the default node name (streaming.AGENT_NODE)."""
    graph = StateGraph(OrchestratorState, context_schema=context_schema)
    graph.add_node(agent_node, make_agent_node(model, system_prompt, tools, max_tool_rounds, today))  # type: ignore[call-overload,arg-type,unused-ignore]
    graph.add_node("tools", ToolNode(list(tools), handle_tool_errors=tool_error, awrap_tool_call=one_at_a_time))
    graph.add_edge(START, agent_node)
    graph.add_conditional_edges(agent_node, tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", agent_node)
    return graph.compile(checkpointer=checkpointer, name="orchestrator_graph")
