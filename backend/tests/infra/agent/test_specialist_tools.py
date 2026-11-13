"""Specialist agents as Orchestrator tools: run_credit_analysis / run_evidence_analysis / draft_clarification persist
through the case service and stream the side effects; Policy Guard runs before record_decision without blocking it.
Also: chat without a model, and a turn's parallel tool calls taking turns on the shared unit of work."""

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock

from src.domain.modules.agents.entity import ClarificationDraft, CreditAnalysis, Evidence, EvidenceFindings, PolicyCheck
from src.domain.modules.agents.service import IClarificationDrafter, ICreditAnalyst, IEvidenceAnalyst, IPolicyGuard
from src.domain.modules.case.entity import Alert
from src.domain.modules.chat.entity import AlertEvent, AssessmentEvent, ErrorEvent, ProgressEvent
from src.domain.modules.statement.entity import DocFocus
from src.infra.agent.context import AgentServices
from src.infra.agent.runtime import Orchestrator
from src.infra.services.chat_service import ChatService
from tests.infra.agent.fakes import ScriptedChatModel, answer, call, score, services, tools_turn
from tests.infra.agent.test_orchestrator import CASE, EVENT_ORDER, kinds, memory_saver, run, tool_results

PROGRAM = "root = Stack([])"


def score_alert() -> Alert:
    return Alert(id="agent-score-1040", severity="warning", title="Скор дунд эрсдэлтэй: 610", source="agent")


def policy_warn_alert() -> Alert:
    return Alert(
        id="agent-policy-1040",
        severity="warning",
        title="Бодлогын шалгалт: анхаарах зүйлтэй",
        evidence=["ЗМС-ийн мэдээлэл татагдаагүй."],
        source="agent",
    )


def specialists() -> dict[str, AsyncMock]:
    credit = AsyncMock(spec=ICreditAnalyst)
    analysis = CreditAnalysis(
        recommendation="request_info",
        factors=score().factors,
        summary="Скор 610, DTI 45.8% — орлогын баримт хэрэгтэй.",
        evidence=[Evidence(source="score_model", ref="Скоринг загвар, DTI дүрэм")],
        alerts=[score_alert(), policy_warn_alert()],
    )
    credit.run.return_value = (analysis, PolicyCheck(status="warn", reasons=["ЗМС-ийн мэдээлэл татагдаагүй."]))
    evidence = AsyncMock(spec=IEvidenceAnalyst)
    evidence.analyze.return_value = EvidenceFindings(
        kind="statement",
        findings=["Сарын дундаж орлого 2,100,000₮."],
        checks=["Цалингийн эх үүсвэрийг шалгах."],
        alerts=[
            Alert(
                id="agent-statement-1040-abcd1234",
                severity="warning",
                title="Мөрийтэй тоглоомын гүйлгээ",
                source="agent",
                focus=DocFocus(label="Мөрийтэй тоглоом", doc="st-1", categories=["gambling"]),
            )
        ],
        evidence=[Evidence(source="statement", ref="Хаан банк 2026-05-01 – 2026-10-31")],
    )
    drafter = AsyncMock(spec=IClarificationDrafter)
    drafter.draft.return_value = ClarificationDraft(
        questions=["Орлогоо баталгаажуулна уу."], message_draft="Сайн байна уу…"
    )
    policy = AsyncMock(spec=IPolicyGuard)
    policy.check.return_value = PolicyCheck(status="pass")
    return {
        "credit_analyst": credit,
        "evidence_analyst": evidence,
        "clarification_drafter": drafter,
        "policy_guard": policy,
    }


def make_chat(model: ScriptedChatModel, svc: AgentServices, agents: dict[str, AsyncMock] | None) -> ChatService:
    orchestrator = Orchestrator(model, "SYSTEM PROMPT", max_tool_rounds=6, open_saver=memory_saver)
    return ChatService(
        orchestrator,
        svc.applications,
        svc.cases,
        svc.scoring,
        svc.statements,
        svc.portfolio,
        **(agents or {}),
    )


async def test_evaluate_flow_with_the_credit_analyst() -> None:
    model = ScriptedChatModel(
        script=[
            tools_turn(
                call("get_application", application_id=1040), call("get_applicant_history", application_id=1040)
            ),
            tools_turn(call("run_credit_analysis", application_id=1040)),
            answer(PROGRAM),
        ]
    )
    svc, agents = services(), specialists()
    events = await run(make_chat(model, svc, agents), "#1040 хүсэлтийг үнэл" + CASE)

    assert EVENT_ORDER.match(kinds(events)), kinds(events)
    assert kinds(events) == "tool tool tool alert alert assessment progress text done"
    agents["credit_analyst"].run.assert_awaited_once_with(1040)

    # The analysis' alerts (score + policy) are raised once, before the assessment that counts them.
    cases: Any = svc.cases
    order = [c[0] for c in cases.mock_calls if c[0] in ("raise_alerts", "save_assessment")]
    assert order == ["raise_alerts", "save_assessment"]
    (raised,) = [c.args[1] for c in cases.raise_alerts.await_args_list]
    assert [a.id for a in raised] == ["agent-score-1040", "agent-policy-1040"]
    assert [e.alert.id for e in events if isinstance(e, AlertEvent)] == ["agent-score-1040", "agent-policy-1040"]

    saved = cases.save_assessment.await_args.args[0]
    assert saved.summary == "Скор 610, DTI 45.8% — орлогын баримт хэрэгтэй."
    assert (saved.score, saved.dti, saved.recommendation) == (610, 45.8, "request_info")  # numbers from scoring
    (assessment,) = [e.assessment for e in events if isinstance(e, AssessmentEvent)]
    assert assessment.alert_ids == ["agent-score-1040"]  # the stamped (saved) version is streamed

    out = tool_results(model)["run_credit_analysis"]
    assert out["score"] == 610 and out["recommendation"] == "request_info"
    assert out["policy"]["status"] == "warn" and out["policy"]["reasons"] == ["ЗМС-ийн мэдээлэл татагдаагүй."]
    assert "must_mention" in out["policy"]
    svc.scoring.score.assert_called()  # type: ignore[attr-defined]


async def test_credit_analysis_policy_comes_from_the_analyst_run() -> None:
    """Policy Guard's verdict is returned by ICreditAnalyst.run, not reverse-engineered from the policy alert."""
    model = ScriptedChatModel(script=[tools_turn(call("run_credit_analysis", application_id=1040)), answer(PROGRAM)])
    svc, agents = services(), specialists()
    analysis, _ = agents["credit_analyst"].run.return_value
    analysis.alerts = [score_alert()]  # no agent-policy alert at all
    agents["credit_analyst"].run.return_value = (analysis, PolicyCheck(status="fail", reasons=["DTI > 40%."]))
    await run(make_chat(model, svc, agents), "#1040 үнэл" + CASE)
    policy = tool_results(model)["run_credit_analysis"]["policy"]
    assert (policy["status"], policy["reasons"]) == ("fail", ["DTI > 40%."]) and "must_mention" in policy


async def test_evidence_analysis_raises_its_alerts() -> None:
    model = ScriptedChatModel(
        script=[tools_turn(call("run_evidence_analysis", kind="statement", application_id=1040)), answer(PROGRAM)]
    )
    svc, agents = services(), specialists()
    events = await run(make_chat(model, svc, agents), "хуулгыг тайлбарла" + CASE)
    assert kinds(events) == "tool alert text done"
    agents["evidence_analyst"].analyze.assert_awaited_once_with("statement", 1040)
    out = tool_results(model)["run_evidence_analysis"]
    assert out["findings"] == ["Сарын дундаж орлого 2,100,000₮."]
    assert out["new_alerts"] == ["agent-statement-1040-abcd1234"]


async def test_draft_clarification_saves_nothing() -> None:
    model = ScriptedChatModel(script=[tools_turn(call("draft_clarification", application_id=1040)), answer(PROGRAM)])
    svc, agents = services(), specialists()
    events = await run(make_chat(model, svc, agents), "тодруулга бэлд" + CASE)
    assert kinds(events) == "tool text done"
    assert tool_results(model)["draft_clarification"]["questions"] == ["Орлогоо баталгаажуулна уу."]
    svc.cases.raise_alerts.assert_not_called()  # type: ignore[attr-defined]
    svc.cases.save_assessment.assert_not_called()  # type: ignore[attr-defined]


async def test_specialist_tools_respect_the_case_scope() -> None:
    model = ScriptedChatModel(script=[tools_turn(call("run_credit_analysis", application_id=1023)), answer(PROGRAM)])
    agents = specialists()
    await run(make_chat(model, services(), agents), "#1023-ийг үнэл" + CASE)
    agents["credit_analyst"].run.assert_not_called()
    assert "#1040 кейсэд хамаарна" in tool_results(model)["run_credit_analysis"]["error"]


async def test_specialist_tools_refuse_without_specialists() -> None:
    model = ScriptedChatModel(script=[tools_turn(call("run_credit_analysis", application_id=1040)), answer(PROGRAM)])
    events = await run(make_chat(model, services(), None), "#1040 үнэл")
    assert kinds(events) == "tool text done"
    assert "тохируулагдаагүй" in tool_results(model)["run_credit_analysis"]["error"]


def decision_message(decision: str = "approve") -> str:
    ctx = {"action": "record_decision", "application_id": 1040, "decision": decision, "comment": "OK"}
    return f"User clicked: #1040\nContext: {json.dumps(ctx)}{CASE}"


async def test_policy_guard_warns_before_the_decision_without_blocking_it() -> None:
    model = ScriptedChatModel(
        script=[tools_turn(call("record_decision", application_id=1040, decision="approve")), answer(PROGRAM)]
    )
    svc, agents = services(), specialists()
    agents["policy_guard"].check.return_value = PolicyCheck(status="fail", reasons=["DTI 45.8% > 40% дүрэм."])
    events = await run(make_chat(model, svc, agents), decision_message())

    assert kinds(events) == "tool alert assessment progress text done"
    agents["policy_guard"].check.assert_awaited_once_with(1040, "approve")
    svc.cases.record_decision.assert_awaited_once_with(1040, "approve", "OK")  # type: ignore[attr-defined]
    cases: Any = svc.cases
    assert [c[0] for c in cases.mock_calls if c[0] in ("raise_alerts", "record_decision")] == [
        "raise_alerts",
        "record_decision",
    ]
    (alert,) = [e.alert for e in events if isinstance(e, AlertEvent)]
    assert alert.id == "agent-policy-1040" and alert.severity == "danger"
    out = tool_results(model)["record_decision"]
    assert out["policy"]["status"] == "fail" and out["policy"]["reasons"] == ["DTI 45.8% > 40% дүрэм."]
    assert "must_mention" in out["policy"]


async def test_policy_pass_and_policy_failure_record_quietly() -> None:
    for side_effect in (None, RuntimeError("guard down")):
        model = ScriptedChatModel(
            script=[tools_turn(call("record_decision", application_id=1040, decision="approve")), answer(PROGRAM)]
        )
        svc, agents = services(), specialists()
        agents["policy_guard"].check.side_effect = side_effect
        events = await run(make_chat(model, svc, agents), decision_message())
        assert kinds(events) == "tool assessment progress text done"
        assert any(isinstance(e, ProgressEvent) for e in events)
        svc.cases.record_decision.assert_awaited_once()  # type: ignore[attr-defined]
        out = tool_results(model)["record_decision"]
        assert ("policy" in out) == (side_effect is None)
        assert "must_mention" not in out.get("policy", {})


async def test_chat_without_a_model_answers_not_configured() -> None:
    chat = ChatService(Orchestrator(None, "", max_tool_rounds=6, open_saver=memory_saver), *vars_of(services()))
    events = [e async for e in chat.stream("t", "сайн уу")]
    assert events == [ErrorEvent(message="Чатын загвар тохируулагдаагүй байна (LLM_API_KEY).")]


def vars_of(svc: AgentServices) -> tuple[Any, ...]:
    return (svc.applications, svc.cases, svc.scoring, svc.statements, svc.portfolio)


async def test_parallel_tool_calls_take_turns_on_the_unit_of_work() -> None:
    svc = services()
    busy = {"n": 0, "max": 0}

    def guarded(value: Any) -> Any:
        async def call_(*_: Any) -> Any:
            busy["n"] += 1
            busy["max"] = max(busy["max"], busy["n"])
            await asyncio.sleep(0.01)
            busy["n"] -= 1
            return value

        return call_

    apps: Any = svc.applications
    apps.get.side_effect = guarded(apps.get.return_value)
    cases: Any = svc.cases
    cases.applicant.side_effect = guarded(cases.applicant.return_value)
    model = ScriptedChatModel(
        script=[
            tools_turn(
                call("get_application", application_id=1040), call("get_applicant_history", application_id=1040)
            ),
            answer(PROGRAM),
        ]
    )
    events = await run(make_chat(model, svc, None), "#1040")
    assert kinds(events).endswith("text done")
    assert busy["max"] == 1
