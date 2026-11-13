"""Smoke test against the real model: uv run pytest -m live (LIVE_LLM_API_KEY; provider/model from .env)."""

import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from src.domain.modules.chat.entity import DoneEvent, TextEvent, ToolEvent
from src.infra.adapters.llm.factory import LlmConfig, load_system_prompt, make_chat_model
from src.infra.agent.runtime import Orchestrator
from src.infra.services.chat_service import ChatService
from tests.infra.agent.fakes import services

pytestmark = pytest.mark.live


@asynccontextmanager
async def saver() -> AsyncIterator[Any]:
    yield InMemorySaver()


async def test_progress_question_calls_get_application_and_renders_openui() -> None:
    from src.config.settings import AppSettings

    s = AppSettings()  # reads backend/.env (conftest blanks LLM_API_KEY in the environment; use LIVE_LLM_API_KEY)
    key = os.environ.get("LIVE_LLM_API_KEY")
    if not key:
        pytest.skip("no LIVE_LLM_API_KEY")
    cfg = LlmConfig(
        provider=s.LLM_PROVIDER, api_key=key, base_url=s.LLM_BASE_URL, reasoning_effort=s.LLM_REASONING_EFFORT
    )
    model = make_chat_model(cfg, s.CHAT_MODEL)
    assert model is not None
    svc = services()
    chat = ChatService(
        Orchestrator(model, load_system_prompt(), max_tool_rounds=6, open_saver=saver),
        svc.applications,
        svc.cases,
        svc.scoring,
        svc.statements,
        svc.portfolio,
    )
    events = [e async for e in chat.stream("live-1", "#1040 хүсэлтийн явц\n\n(Идэвхтэй кейс: #1040)")]
    assert events[-1] == DoneEvent()
    assert "get_application" in [e.name for e in events if isinstance(e, ToolEvent)]
    text = "".join(e.delta for e in events if isinstance(e, TextEvent))
    assert re.search(r"root\s*=\s*Stack\(", text)
