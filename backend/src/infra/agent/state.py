"""LangGraph state of orchestrator_graph (docs/agent-design.md §5.4)."""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class OrchestratorState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    case_id: int | None  # from "(Идэвхтэй кейс: #id)" of the latest message
