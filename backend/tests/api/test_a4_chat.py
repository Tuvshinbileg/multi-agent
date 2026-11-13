"""POST /api/chat: SSE framing, headers, DTO mapping and the event-order contract."""

import json
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from dependency_injector import providers
from fastapi import FastAPI
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import TypeAdapter

from src.api.middlewares.error_handler import install_error_handlers
from src.api.path import chat as chat_router
from src.api.schemas.chat import ChatEventDTO
from src.config.dependency import Container
from src.domain.modules.case.entity import Alert
from src.domain.modules.chat.entity import AlertEvent, ChatEvent, DoneEvent, TextEvent, ToolEvent
from src.domain.modules.chat.service import IChatAgent
from src.infra.agent.runtime import Orchestrator
from src.infra.services.chat_service import ChatService
from tests.infra.agent.fakes import ScriptedChatModel, answer, call, services, tools_turn

EVENT_ORDER = re.compile(r"^(tool )*(alert )*(assessment )?(progress )?(focus )?(text )*(done|error)$")


class ListAgent(IChatAgent):
    def __init__(self, events: list[ChatEvent], fail: bool = False) -> None:
        self.events, self.fail, self.calls = events, fail, []  # type: ignore[var-annotated]

    async def stream(self, thread_id: str, message: str) -> AsyncIterator[ChatEvent]:
        self.calls.append((thread_id, message))
        for e in self.events:
            yield e
        if self.fail:
            raise RuntimeError("boom")


@pytest.fixture
def container() -> Iterator[Container]:
    c = Container()
    yield c
    c.unwire()


def make_app(container: Container) -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.include_router(chat_router.router, prefix="/api")
    container.wire(modules=[chat_router])
    return app


async def post(app: FastAPI, body: dict[str, Any]) -> tuple[httpx.Response, list[dict[str, Any]]]:
    transport = httpx.ASGITransport(app=app)
    async with (
        httpx.AsyncClient(transport=transport, base_url="http://test") as client,
        client.stream("POST", "/api/chat", json=body) as r,
    ):
        raw = "".join([chunk async for chunk in r.aiter_text()])
    frames = [json.loads(f[len("data: ") :]) for f in raw.split("\n\n") if f.startswith("data: ")]
    return r, frames


def check_contract(frames: list[dict[str, Any]]) -> None:
    adapter: TypeAdapter[Any] = TypeAdapter(ChatEventDTO)
    for f in frames:
        adapter.validate_python(f)
    order = " ".join(f["type"] for f in frames)
    assert EVENT_ORDER.match(order), order


async def test_sse_frames_and_headers(container: Container) -> None:
    alert = Alert(id="agent-score-1040", severity="warning", title="Скор дунд", source="agent")
    agent = ListAgent(
        [ToolEvent(name="get_application"), AlertEvent(alert=alert), TextEvent(delta="root"), DoneEvent()]
    )
    container.chat_agent.override(agent)
    r, frames = await post(make_app(container), {"thread_id": "case-1040", "message": "#1040 явц"})

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["cache-control"] == "no-cache" and r.headers["x-accel-buffering"] == "no"
    assert frames == [
        {"type": "tool", "name": "get_application"},
        {
            "type": "alert",
            "alert": {"id": "agent-score-1040", "severity": "warning", "title": "Скор дунд", "source": "agent"},
        },
        {"type": "text", "delta": "root"},
        {"type": "done"},
    ]
    assert agent.calls == [("case-1040", "#1040 явц")]


async def test_failing_agent_ends_with_error(container: Container) -> None:
    container.chat_agent.override(ListAgent([ToolEvent(name="get_application")], fail=True))
    _, frames = await post(make_app(container), {"thread_id": "t", "message": "x"})
    check_contract(frames)
    assert frames[-1]["type"] == "error"


async def test_request_validation(container: Container) -> None:
    container.chat_agent.override(ListAgent([DoneEvent()]))
    transport = httpx.ASGITransport(app=make_app(container))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/chat", json={"thread_id": "t", "message": ""})
    assert r.status_code == 422 and "message" in r.json()["errors"]


async def test_not_wired_is_501(container: Container) -> None:
    container.chat_agent.override(providers.Dependency(instance_of=IChatAgent))
    transport = httpx.ASGITransport(app=make_app(container))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.post("/api/chat", json={"thread_id": "t", "message": "x"})
    assert r.status_code == 501


async def test_end_to_end_evaluate_through_the_graph(container: Container) -> None:
    @asynccontextmanager
    async def saver() -> AsyncIterator[InMemorySaver]:
        yield InMemorySaver()

    model = ScriptedChatModel(
        script=[
            tools_turn(
                call("get_application", application_id=1040),
                call("get_applicant_history", application_id=1040),
                call("calculate_score", application_id=1040),
            ),
            answer('root = Stack([score])\nscore = ScoreCard(1040, 610, "medium", [], 45.8)'),
        ]
    )
    svc = services()
    orchestrator = Orchestrator(model, "SYSTEM", max_tool_rounds=6, open_saver=saver)
    container.chat_agent.override(
        ChatService(orchestrator, svc.applications, svc.cases, svc.scoring, svc.statements, svc.portfolio)
    )
    _, frames = await post(make_app(container), {"thread_id": "case-1040", "message": "#1040 хүсэлтийг үнэл"})

    check_contract(frames)
    types = [f["type"] for f in frames]
    assert types[:6] == ["tool", "tool", "tool", "alert", "assessment", "progress"] and types[-1] == "done"
    assessment = next(f["assessment"] for f in frames if f["type"] == "assessment")
    assert assessment["generated_at"].endswith("Z") and "decision" not in assessment
    assert assessment["info_fetched"] == {"zms": "2026-11-05 14:15"}
    text = "".join(f["delta"] for f in frames if f["type"] == "text")
    assert text.startswith("root = Stack([score])")
