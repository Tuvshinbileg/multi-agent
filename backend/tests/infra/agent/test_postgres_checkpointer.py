"""LangGraph checkpointer on Postgres (AsyncPostgresSaver on a psycopg pool, settings.checkpointer_conn)."""

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from src.config.settings import AppSettings
from src.infra.agent.checkpointer import is_postgres, open_checkpointer
from tests.infra.agent.fakes import ScriptedChatModel, answer, services
from tests.infra.agent.test_orchestrator import kinds, make_chat, run

pytestmark = pytest.mark.postgres


async def test_thread_history_persists_across_a_fresh_orchestrator(postgres_url: str) -> None:
    conn = AppSettings(DATABASE_URL=postgres_url).checkpointer_conn  # type: ignore[call-arg]
    assert is_postgres(conn)
    model = ScriptedChatModel(script=[answer("root = Stack([a])"), answer("root = Stack([b])")])

    chat = make_chat(model, services(), saver=lambda: open_checkpointer(conn))
    assert kinds(await run(chat, "эхний асуулт", thread="case-1040")) == "text done"
    await chat._orchestrator.aclose()  # a fresh process: new pool, same database

    chat = make_chat(model, services(), saver=lambda: open_checkpointer(conn))
    assert kinds(await run(chat, "хоёр дахь асуулт", thread="case-1040")) == "text done"
    await chat._orchestrator.aclose()

    history = model.requests[1]["messages"][1:]
    assert [type(m) for m in history] == [HumanMessage, AIMessage, HumanMessage]
    assert [m.content for m in history[::2]] == ["эхний асуулт", "хоёр дахь асуулт"]

    # Another thread starts empty.
    other = ScriptedChatModel(script=[answer("root = Stack([c])")])
    chat = make_chat(other, services(), saver=lambda: open_checkpointer(conn))
    await run(chat, "шинэ", thread="case-1018")
    await chat._orchestrator.aclose()
    assert [type(m) for m in other.requests[0]["messages"][1:]] == [HumanMessage]
