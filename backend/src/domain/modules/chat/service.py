from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from src.domain.modules.chat.entity import ChatEvent


class IChatAgent(ABC):
    """The Orchestrator (LangGraph orchestrator_graph). Persists side effects before emitting them."""

    @abstractmethod
    def stream(self, thread_id: str, message: str) -> AsyncIterator[ChatEvent]:
        """One chat turn. A message ending in "(Идэвхтэй кейс: #id)" is scoped to that case."""
