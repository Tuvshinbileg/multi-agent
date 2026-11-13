"""The `agent` node of orchestrator_graph: Claude with the tools bound."""

from collections.abc import Awaitable, Callable, Sequence
from datetime import date
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage
from langchain_core.tools import BaseTool
from langgraph.runtime import Runtime

from src.infra.adapters.llm.factory import system_message, tool_choice_none
from src.infra.agent.context import AgentContext
from src.infra.agent.pii import scrub_message
from src.infra.agent.state import OrchestratorState
from src.infra.agent.tools._common import call_key

AgentNode = Callable[[OrchestratorState, Runtime[AgentContext]], Awaitable[dict[str, Any]]]


def tool_rounds(messages: Sequence[BaseMessage]) -> int:
    """Tool-calling model turns since the latest user message."""
    n = 0
    for m in reversed(messages):
        if isinstance(m, HumanMessage):
            break
        if isinstance(m, AIMessage) and m.tool_calls:
            n += 1
    return n


def turn_notes(ctx: AgentContext, today: date, rounds_left: int) -> str:
    """Short per-turn rules, after the cached prompt (they never break the cache prefix)."""
    notes = [
        f"Today is {today.isoformat()}.",
        # The generated system prompt still names calculate_score for evaluation (frontend prompt-options.ts).
        "To evaluate an application call get_application, get_applicant_history and run_credit_analysis "
        "(not calculate_score); render ScoreCard from run_credit_analysis.",
    ]
    if ctx.case_id is not None:
        notes.append(f"This thread is scoped to case #{ctx.case_id}: tools only accept application_id {ctx.case_id}.")
    if ctx.decision is not None:
        d = ctx.decision
        notes.append(
            f"The officer confirmed a decision in DecisionPanel: application_id={d.application_id}, "
            f'decision="{d.decision}". Call record_decision with exactly these values.'
        )
    else:
        notes.append("No decision was confirmed in this message: do not call record_decision.")
    if ctx.render_retry:
        notes.append(
            "Render errors were reported for your previous answer: regenerate that answer with the errors "
            "fixed. Reuse the data already in this thread; call tools only if it is missing."
        )
    if rounds_left <= 0:
        notes.append("The tool-call budget for this message is used up: answer now with the data you have.")
    return "\n".join(notes)


def unique_tool_calls(message: BaseMessage) -> BaseMessage:
    """Drops repeated calls (same tool, same arguments) within one reply; some models emit the same read
    several times in parallel. Each kept call still gets exactly one ToolMessage."""
    if not isinstance(message, AIMessage) or len(message.tool_calls) < 2:
        return message
    seen: set[str] = set()
    kept = []
    for call in message.tool_calls:
        key = call_key(call["name"], call["args"])
        if key not in seen:
            seen.add(key)
            kept.append(call)
    if len(kept) == len(message.tool_calls):
        return message
    ids = {c["id"] for c in kept}
    extra = dict(message.additional_kwargs)
    if isinstance(extra.get("tool_calls"), list):  # provider-raw copy (OpenAI format) must agree
        extra["tool_calls"] = [c for c in extra["tool_calls"] if c.get("id") in ids]
    return message.model_copy(update={"tool_calls": kept, "additional_kwargs": extra})


EMPTY_ANSWER_NOTE = (
    "Your previous reply was empty. Write the final answer now as an OpenUI program, using the tool results "
    "already in this thread."
)


def make_agent_node(
    model: BaseChatModel,
    system_prompt: str,
    tools: Sequence[BaseTool],
    max_tool_rounds: int,
    today: Callable[[], date] = date.today,
) -> AgentNode:
    with_tools = model.bind_tools(tools)
    # Last round: tools stay declared (the history holds tool_use blocks) but the model may not call them.
    no_more_tools = model.bind_tools(tools, tool_choice=tool_choice_none(model))

    async def agent(state: OrchestratorState, runtime: Runtime[AgentContext]) -> dict[str, Any]:
        rounds_left = max_tool_rounds - tool_rounds(state["messages"])
        llm = with_tools if rounds_left > 0 else no_more_tools
        system = system_message(model, system_prompt, turn_notes(runtime.context, today(), rounds_left))
        history: list[AnyMessage] = [scrub_message(m) for m in state["messages"]]  # type: ignore[misc]
        response = await llm.ainvoke([system, *history])
        if not response.tool_calls and not str(response.text).strip():
            # Some models (DeepSeek on ai&) occasionally end a long tool run with an empty answer. One retry,
            # tools off, with an explicit instruction; the empty message is not kept in the thread.
            retry_notes = turn_notes(runtime.context, today(), 0) + "\n" + EMPTY_ANSWER_NOTE
            response = await no_more_tools.ainvoke([system_message(model, system_prompt, retry_notes), *history])
        return {"messages": [unique_tool_calls(response)]}

    return agent
