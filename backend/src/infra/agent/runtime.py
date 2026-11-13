"""Process-wide holder of the compiled orchestrator_graph and its checkpointer (a Container Singleton).

The checkpointer needs an open connection, so the graph is compiled lazily on the first chat turn (inside the
running event loop) and closed with `aclose()` at shutdown.
"""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack
from typing import Any

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver

from src.infra.adapters.llm.factory import is_anthropic
from src.infra.agent.checkpointer import open_checkpointer
from src.infra.agent.graphs.orchestrator import OrchestratorGraph, build_orchestrator_graph, recursion_limit

CheckpointerOpener = Callable[[], AbstractAsyncContextManager[BaseCheckpointSaver[Any]]]


class ModelNotConfiguredError(RuntimeError):
    """No chat model (no / empty LLM_API_KEY): chat answers with a clear message instead of failing."""


class Orchestrator:
    def __init__(
        self,
        model: BaseChatModel | None,
        system_prompt: str,
        *,
        max_tool_rounds: int,
        checkpointer_conn: str | None = None,
        open_saver: CheckpointerOpener | None = None,
    ) -> None:
        if open_saver is None and checkpointer_conn is None:
            raise ValueError("Orchestrator needs checkpointer_conn or open_saver")
        self._model = model
        self._prompt = system_prompt
        self.max_tool_rounds = max_tool_rounds
        self._open_saver: CheckpointerOpener = open_saver or (lambda: open_checkpointer(checkpointer_conn or ""))
        self._graph: OrchestratorGraph | None = None
        self._stack: AsyncExitStack | None = None
        self._lock = asyncio.Lock()

    @property
    def configured(self) -> bool:
        return self._model is not None

    @property
    def live_text(self) -> bool:
        """Stream answer tokens as they come. Only for providers whose turns never mix an answer with tool
        calls (Claude); others send each answer whole when the turn ends (see ChatEventAssembler)."""
        return self._model is not None and is_anthropic(self._model)

    @property
    def recursion_limit(self) -> int:
        return recursion_limit(self.max_tool_rounds)

    async def graph(self) -> OrchestratorGraph:
        if self._model is None:
            raise ModelNotConfiguredError("no chat model")
        model = self._model
        if self._graph is None:
            async with self._lock:
                if self._graph is None:
                    stack = AsyncExitStack()
                    saver = await stack.enter_async_context(self._open_saver())
                    self._graph = build_orchestrator_graph(
                        model, self._prompt, max_tool_rounds=self.max_tool_rounds, checkpointer=saver
                    )
                    self._stack = stack
        return self._graph

    async def aclose(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._stack, self._graph = None, None
