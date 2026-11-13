"""orchestrator_graph end to end with a scripted model: node flow, tool calls, side effects, SSE event order,
case scope, the record_decision gate and the PII rule."""

import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

from src.domain.modules.application.exceptions import ApplicationNotFoundError
from src.domain.modules.chat.entity import (
    AlertEvent,
    AssessmentEvent,
    ChatEvent,
    DoneEvent,
    ErrorEvent,
    FocusEvent,
    ProgressEvent,
    TextEvent,
    ToolEvent,
)
from src.domain.shared.register import REGISTER_RE
from src.infra.agent.checkpointer import open_checkpointer
from src.infra.agent.context import AgentServices
from src.infra.agent.runtime import Orchestrator
from src.infra.services.chat_service import ChatService
from tests.infra.agent.fakes import (
    FULL_REGISTER,
    ScriptedChatModel,
    answer,
    call,
    model_payloads,
    services,
    tools_turn,
)

EVENT_ORDER = re.compile(r"^(tool )*(alert )*(assessment )?(progress )?(focus )?(text )*(done|error)$")
REGISTER_ANYWHERE = re.compile(REGISTER_RE.pattern.strip("^$"))

EVAL_PROGRAM = (
    'root = Stack([header, score])\nheader = CardHeader("Хүсэлт #1040", "12,000,000₮")\n'
    'score = ScoreCard(1040, 610, "medium", [], 45.8)'
)
CASE = "\n\n(Идэвхтэй кейс: #1040)"


@asynccontextmanager
async def memory_saver() -> AsyncIterator[BaseCheckpointSaver[Any]]:
    yield InMemorySaver()


def make_chat(
    model: ScriptedChatModel, svc: AgentServices, *, rounds: int = 6, saver: Any = memory_saver
) -> ChatService:
    orchestrator = Orchestrator(model, "SYSTEM PROMPT", max_tool_rounds=rounds, open_saver=saver)
    return ChatService(orchestrator, svc.applications, svc.cases, svc.scoring, svc.statements, svc.portfolio)


async def run(chat: ChatService, message: str, thread: str = "t1") -> list[ChatEvent]:
    return [e async for e in chat.stream(thread, message)]


def kinds(events: list[ChatEvent]) -> str:
    names = {
        ToolEvent: "tool",
        AlertEvent: "alert",
        AssessmentEvent: "assessment",
        ProgressEvent: "progress",
        FocusEvent: "focus",
        TextEvent: "text",
        DoneEvent: "done",
        ErrorEvent: "error",
    }
    out: list[str] = []
    for e in events:
        name = names[type(e)]
        if not (name == "text" and out and out[-1] == "text"):  # text chunks count as one
            out.append(name)
    return " ".join(out)


def text_of(events: list[ChatEvent]) -> str:
    return "".join(e.delta for e in events if isinstance(e, TextEvent))


def tool_results(model: ScriptedChatModel) -> dict[str, Any]:
    last = model.requests[-1]["messages"]
    return {m.name: json.loads(str(m.content)) for m in last if isinstance(m, ToolMessage)}


async def test_evaluate_flow_matches_the_mock_contract() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(
                call("get_application", application_id=1040),
                call("get_applicant_history", application_id=1040),
                preamble="Хүсэлтийг шалгая.",  # dropped: text before tool calls would break the order
            ),
            tools_turn(call("calculate_score", application_id=1040)),
            answer(EVAL_PROGRAM),
        ]
    )
    svc = services()
    events = await run(make_chat(model, svc), "#1040 хүсэлтийг үнэл")

    assert EVENT_ORDER.match(kinds(events)), kinds(events)
    assert kinds(events) == "tool tool tool alert assessment progress text done"
    assert [e.name for e in events if isinstance(e, ToolEvent)] == [
        "get_application",
        "get_applicant_history",
        "calculate_score",
    ]
    assert text_of(events) == EVAL_PROGRAM
    # Not Claude → the answer is sent whole when the turn ends (see test_answer_then_tool_call_is_not_duplicated).
    assert len([e for e in events if isinstance(e, TextEvent)]) == 1

    (alert,) = [e.alert for e in events if isinstance(e, AlertEvent)]
    assert alert.id == "agent-score-1040" and alert.severity == "warning" and alert.source == "agent"
    (assessment,) = [e.assessment for e in events if isinstance(e, AssessmentEvent)]
    assert assessment.score == 610 and assessment.alert_ids == ["agent-score-1040"]  # saved (stamped) version
    assert assessment.summary.startswith("Скор 610, DTI 45.8% — нэмэлт баримт")
    assert any(isinstance(e, ProgressEvent) for e in events)

    # Persisted before emitted: alerts first, then the assessment (its basis counts its own alert).
    cases = svc.cases
    assert isinstance(cases, AsyncMock)
    order = [c[0] for c in cases.mock_calls if c[0] in ("raise_alerts", "save_assessment")]
    assert order == ["raise_alerts", "save_assessment"]

    # Node flow: agent → tools → agent → tools → agent; the model got the score from code.
    assert len(model.requests) == 3
    score = tool_results(model)["calculate_score"]
    assert score["score"] == 610 and score["dti"] == 45.8 and score["recommendation"] == "request_info"
    assert model.requests[0]["tool_choice"] is None
    assert "record_decision" in model.requests[0]["tools"]


async def test_low_risk_score_raises_no_alert() -> None:
    svc = services()
    from tests.infra.agent.fakes import score

    svc.scoring.score.return_value = score("low")  # type: ignore[attr-defined]
    model = ScriptedChatModel(script=[tools_turn(call("calculate_score", application_id=1040)), answer(EVAL_PROGRAM)])
    events = await run(make_chat(model, svc), "#1040 хүсэлтийг үнэл")
    assert kinds(events).startswith("tool assessment text")
    svc.cases.raise_alerts.assert_not_called()  # type: ignore[attr-defined]


async def test_static_prompt_first_and_turn_notes_follow() -> None:
    # The static prompt is the cached prefix (ai& caches prefixes; Anthropic gets a breakpoint — see
    # tests/infra/services/test_a2_advice.py::test_anthropic_keeps_cache_breakpoint).
    model = ScriptedChatModel(script=[answer("root = Stack([])")])
    await run(make_chat(model, services()), "сайн уу" + CASE)
    system = model.requests[0]["messages"][0].content
    assert isinstance(system, str) and system.startswith("SYSTEM PROMPT\n\n")
    notes = system.removeprefix("SYSTEM PROMPT\n\n")
    assert "case #1040" in notes and "do not call record_decision" in notes


async def test_no_register_or_protected_attribute_reaches_the_model() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(call("get_case_info", application_id=1040), call("get_application", application_id=1040)),
            answer("root = Stack([])"),
        ]
    )
    events = await run(make_chat(model, services()), f"{FULL_REGISTER} регистртэй зээлдэгчийн ХУР{CASE}")
    assert events[-1] == DoneEvent()

    payloads = model_payloads(model)
    assert payloads and not [p for p in payloads if REGISTER_ANYWHERE.search(p)]
    joined = "\n".join(payloads)
    assert "УБ****78" in joined  # the masked form is what the model works with
    info = tool_results(model)["get_case_info"]["info"]["khur"]
    assert [i["label"] for i in info["summary"]] == ["Сарын орлого (НДШ)"]
    assert info["sections"][0]["columns"] == ["Хамаарал", "Регистр"]
    assert info["fetched_at"] == "2026-11-05 14:20"
    # Saved ХУР pulls keep «Нас», «Хүйс», «Төрсөн огноо» for the officer; the model never sees them.
    for protected in ('"Нас"', '"Хүйс"', '"Төрсөн огноо"', "1990-01-01", '"эм"'):
        assert protected not in joined, protected


async def test_register_in_user_text_is_masked_in_the_checkpoint() -> None:
    saver = InMemorySaver()

    @asynccontextmanager
    async def opener() -> AsyncIterator[BaseCheckpointSaver[Any]]:
        yield saver

    model = ScriptedChatModel(script=[answer("root = Stack([])")])
    await run(make_chat(model, services(), saver=opener), f"{FULL_REGISTER} хэн бэ?")
    stored = json.dumps([str(c) for c in saver.storage.values()], ensure_ascii=False)
    assert FULL_REGISTER not in stored


async def test_case_scope_refuses_other_applications() -> None:
    model = ScriptedChatModel(
        script=[tools_turn(call("get_application", application_id=1023)), answer("root = Stack([])")]
    )
    svc = services()
    events = await run(make_chat(model, svc), "#1023 хаана явж байна?" + CASE)
    assert kinds(events) == "tool text done"
    svc.applications.get.assert_not_called()  # type: ignore[attr-defined]
    assert "#1040 кейсэд хамаарна" in tool_results(model)["get_application"]["error"]


async def test_record_decision_needs_the_decision_panel_context() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(call("record_decision", application_id=1040, decision="approve", comment="за")),
            answer("root = Stack([])"),
        ]
    )
    svc = services()
    events = await run(make_chat(model, svc), "#1040-ийг батал")
    assert kinds(events) == "tool text done"
    svc.cases.record_decision.assert_not_called()  # type: ignore[attr-defined]
    assert "DecisionPanel" in tool_results(model)["record_decision"]["error"]


async def test_record_decision_from_decision_panel() -> None:
    ctx = {"action": "record_decision", "application_id": 1040, "decision": "reject", "comment": "DTI өндөр"}
    message = f"User clicked: #1040 хүсэлт: Татгалзах — DTI өндөр\nContext: {json.dumps(ctx, ensure_ascii=False)}"
    model = ScriptedChatModel(
        script=[
            # The model paraphrases the comment; the officer's own text is what gets recorded.
            tools_turn(call("record_decision", application_id=1040, decision="reject", comment="өндөр DTI")),
            answer('root = Stack([ok])\nok = Callout("error", "Шийдвэр бүртгэгдлээ", "Хүсэлт #1040: Татгалзах")'),
        ]
    )
    svc = services()
    events = await run(make_chat(model, svc), message + CASE)
    assert kinds(events).startswith("tool assessment progress text")
    assert events[-1] == DoneEvent()
    svc.cases.record_decision.assert_awaited_once_with(1040, "reject", "DTI өндөр")  # type: ignore[attr-defined]
    progress = next(e.progress for e in events if isinstance(e, ProgressEvent))
    assert progress.state == "rejected"
    assert "record_decision with exactly these values" in model.requests[0]["messages"][0].content


async def test_record_decision_rejects_other_values_than_confirmed() -> None:
    ctx = {"action": "record_decision", "application_id": 1040, "decision": "reject", "comment": ""}
    model = ScriptedChatModel(
        script=[
            tools_turn(call("record_decision", application_id=1040, decision="approve")),
            answer("root = Stack([])"),
        ]
    )
    svc = services()
    await run(make_chat(model, svc), f"User clicked: x\nContext: {json.dumps(ctx)}")
    svc.cases.record_decision.assert_not_called()  # type: ignore[attr-defined]


async def test_focus_event_and_counts_only() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(
                call("get_statement_transactions", application_id=1040, label="Орлогын гүйлгээ", direction="in")
            ),
            answer('root = Stack([ref])\nref = DocRef("Орлогын гүйлгээ", "in", null)'),
        ]
    )
    svc = services()
    events = await run(make_chat(model, svc), "орлого орж ирсэн хэсгийг харуул" + CASE)
    assert kinds(events).startswith("tool focus text")
    focus = next(e.focus for e in events if isinstance(e, FocusEvent))
    assert focus.label == "Орлогын гүйлгээ" and focus.direction == "in"
    assert set(tool_results(model)["get_statement_transactions"]) == {
        "application_id",
        "focus",
        "count",
        "total_in",
        "total_out",
    }


async def test_domain_errors_go_back_to_the_model() -> None:
    model = ScriptedChatModel(
        script=[tools_turn(call("get_application", application_id=9999)), answer("root = Stack([])")]
    )
    svc = services()
    svc.applications.get.side_effect = ApplicationNotFoundError("#9999 хүсэлт олдсонгүй")  # type: ignore[attr-defined]
    events = await run(make_chat(model, svc), "#9999 явц")
    assert kinds(events) == "tool text done"
    assert tool_results(model)["get_application"] == {"error": "#9999 хүсэлт олдсонгүй"}


async def test_unexpected_failure_ends_with_error_after_flushing_side_effects() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(
                call("get_application", application_id=1040),
                call("get_case_statements", application_id=1040),
            )
        ]
    )
    svc = services()
    svc.statements.list_for_case.side_effect = RuntimeError("db down")  # type: ignore[attr-defined]
    events = await run(make_chat(model, svc), "#1040 хуулга")
    assert EVENT_ORDER.match(kinds(events)), kinds(events)
    assert isinstance(events[-1], ErrorEvent) and "db down" not in events[-1].message


async def test_tool_rounds_are_capped() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(call("get_application", "c1", application_id=1040)),
            tools_turn(call("get_application", "c2", application_id=1040)),
            answer("root = Stack([])"),
        ]
    )
    events = await run(make_chat(model, services(), rounds=2), "#1040")
    assert kinds(events) == "tool tool progress text done"
    assert [r["tool_choice"] for r in model.requests] == [None, None, "none"]
    assert "budget for this message is used up" in model.requests[2]["messages"][0].content


async def test_plain_text_answer_is_sent_at_turn_end() -> None:
    model = ScriptedChatModel(script=[answer("Сайн байна уу!")])
    events = await run(make_chat(model, services()), "сайн уу")
    assert kinds(events) == "text done" and text_of(events) == "Сайн байна уу!"


async def test_thread_history_persists_in_sqlite_checkpointer(tmp_path: Path) -> None:
    db = str(tmp_path / "cp.db")
    model = ScriptedChatModel(script=[answer("root = Stack([a])"), answer("root = Stack([b])")])
    chat = make_chat(model, services(), saver=lambda: open_checkpointer(db))
    await run(chat, "эхний асуулт", thread="case-1040")
    await chat._orchestrator.aclose()  # a fresh process: reopen the same file
    chat = make_chat(model, services(), saver=lambda: open_checkpointer(db))
    await run(chat, "хоёр дахь асуулт", thread="case-1040")
    await chat._orchestrator.aclose()
    history = model.requests[1]["messages"][1:]
    assert [type(m) for m in history] == [HumanMessage, AIMessage, HumanMessage]
    assert history[0].content == "эхний асуулт"


async def test_checkpointer_failure_is_an_error_event() -> None:
    @asynccontextmanager
    async def broken() -> AsyncIterator[BaseCheckpointSaver[Any]]:
        raise OSError("no db")
        yield  # pragma: no cover

    events = await run(make_chat(ScriptedChatModel(script=[]), services(), saver=broken), "сайн уу")
    assert kinds(events) == "error"


@pytest.mark.parametrize("rounds", [1, 6])
def test_recursion_limit_leaves_room_for_the_last_answer(rounds: int) -> None:
    orch = Orchestrator(ScriptedChatModel(script=[]), "", max_tool_rounds=rounds, open_saver=memory_saver)
    assert orch.recursion_limit == 2 * rounds + 2


async def test_answer_then_tool_call_is_not_duplicated() -> None:
    """DeepSeek on ai& may write a whole program and then call a tool in the same turn, then write it again."""
    model = ScriptedChatModel(
        script=[
            tools_turn(call("get_application", application_id=1040), preamble=EVAL_PROGRAM),
            answer(EVAL_PROGRAM),
        ]
    )
    events = await run(make_chat(model, services()), "#1040 хүсэлтийг үнэл")
    assert text_of(events) == EVAL_PROGRAM
    assert EVENT_ORDER.match(kinds(events)), kinds(events)


async def test_empty_final_answer_is_retried_once() -> None:
    model = ScriptedChatModel(script=[answer("\n\n"), answer("root = Stack([])")])
    events = await run(make_chat(model, services()), "сайн уу")
    assert text_of(events) == "root = Stack([])"
    assert model.requests[1]["tool_choice"] == "none"
    assert "previous reply was empty" in model.requests[1]["messages"][0].content


async def test_repeated_tool_calls_in_one_reply_run_once() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(call("get_portfolio_stats"), call("get_portfolio_stats"), call("get_portfolio_stats")),
            answer("root = Stack([])"),
        ]
    )
    svc = services()
    events = await run(make_chat(model, svc), "Портфолио?")
    assert [e.name for e in events if isinstance(e, ToolEvent)] == ["get_portfolio_stats"]
    assert svc.portfolio.stats.await_count == 1  # type: ignore[attr-defined]


async def test_reads_repeated_in_a_later_round_are_served_from_the_turn_cache() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(call("get_portfolio_stats")),
            tools_turn(call("get_portfolio_stats")),
            answer("root = Stack([])"),
        ]
    )
    svc = services()
    events = await run(make_chat(model, svc), "Портфолио?")
    assert [e.name for e in events if isinstance(e, ToolEvent)] == ["get_portfolio_stats", "get_portfolio_stats"]
    assert svc.portfolio.stats.await_count == 1  # type: ignore[attr-defined]
