"""Test doubles for the Orchestrator: a scripted tool-calling chat model and AsyncMock services."""

import json
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationSummary, PortfolioStats
from src.domain.modules.application.service import ApplicationDetail, IApplicationService, IPortfolioService
from src.domain.modules.case.entity import Alert, Assessment, CaseProgress, DecisionRecord, ProgressEvent
from src.domain.modules.case.service import CaseApplicant, DecisionOutcome, ICaseService
from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.scoring.entity import ScoreFactor, ScoreResult
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.service import IStatementService
from src.infra.agent.context import AgentServices

FULL_REGISTER = "УБ12345678"


def call(name: str, call_id: str | None = None, **args: Any) -> dict[str, Any]:
    return {"name": name, "args": args, "id": call_id or f"call_{name}", "type": "tool_call"}


def tools_turn(*calls: dict[str, Any], preamble: str = "") -> AIMessage:
    return AIMessage(content=preamble, tool_calls=list(calls))


def answer(text: str) -> AIMessage:
    return AIMessage(content=text)


class ScriptedChatModel(BaseChatModel):
    """Replays scripted AIMessages, streaming them in small chunks (text first, then tool-call chunks, as
    Claude does). Records every request (messages + bound kwargs) for assertions."""

    script: list[AIMessage]
    chunk_size: int = 7
    bound: dict[str, Any] = Field(default_factory=dict)
    # Shared between bind_tools() copies.
    log: dict[str, Any] = Field(default_factory=lambda: {"i": 0, "requests": []})

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], *, tool_choice: Any = None, **kwargs: Any) -> "ScriptedChatModel":  # type: ignore[override]
        return self.model_copy(update={"bound": {"tools": [t.name for t in tools], "tool_choice": tool_choice}})

    @property
    def requests(self) -> list[dict[str, Any]]:
        return self.log["requests"]  # type: ignore[no-any-return]

    def _next(self, messages: list[BaseMessage]) -> AIMessage:
        self.log["requests"].append({"messages": list(messages), **self.bound})
        i = self.log["i"]
        if i >= len(self.script):
            raise AssertionError(f"model called {i + 1} times, script has {len(self.script)} turns")
        self.log["i"] = i + 1
        msg = self.script[i]
        return msg.model_copy(update={"id": f"run-{i}"})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        msg = self._next(messages)
        text = str(msg.content)
        for k in range(0, len(text), self.chunk_size):
            yield ChatGenerationChunk(message=AIMessageChunk(content=text[k : k + self.chunk_size], id=msg.id))
        if msg.tool_calls:
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content="",
                    id=msg.id,
                    tool_call_chunks=[
                        {"name": tc["name"], "args": json.dumps(tc["args"]), "id": tc["id"], "index": n}
                        for n, tc in enumerate(msg.tool_calls)
                    ],
                )
            )


def model_payloads(model: ScriptedChatModel) -> list[str]:
    """Everything the model was sent, as text (system, user, AI tool calls, tool results)."""
    out: list[str] = []
    for req in model.requests:
        for m in req["messages"]:
            out.append(json.dumps(m.content, ensure_ascii=False) if not isinstance(m.content, str) else m.content)
            if isinstance(m, AIMessage):
                out.append(json.dumps(m.tool_calls, ensure_ascii=False))
    return out


# --- domain fixtures -------------------------------------------------------------------------------------------


def applicant() -> Applicant:
    return Applicant(
        id=7,
        last_name="Батсүх",
        first_name="Номин",
        register_masked="УБ****78",
        phone="99112233",
        employment_type="salaried",
        monthly_income=2_200_000,
        customer_since=date(2021, 4, 12),
        active_loans=1,
        overdue_loans=1,
    )


def application(app_id: int = 1040) -> Application:
    return Application(
        id=app_id,
        applicant_id=7,
        loan_type="consumer",
        amount=12_000_000,
        term_months=24,
        status="in_review",
        submitted_at=date(2026, 10, 22),
        employment_type="salaried",
        monthly_income=2_200_000,
    )


def progress(app_id: int = 1040) -> CaseProgress:
    return CaseProgress(
        application_id=app_id,
        current_step="analysis",
        state="waiting",
        events=[
            ProgressEvent(step="received", date="2026-10-22"),
            ProgressEvent(step="data_fetch", date="2026-10-24"),
            ProgressEvent(step="analysis", note="ЗМС-д хугацаа хэтэрсэн зээл илэрсэн — тайлбар хүлээж буй"),
        ],
    )


def score(risk: str = "medium") -> ScoreResult:
    return ScoreResult(
        score=610 if risk == "medium" else 820,
        risk_level=risk,  # type: ignore[arg-type]
        dti=45.8,
        factors=[
            ScoreFactor(label="Өр/орлогын харьцаа", impact="negative", detail="DTI 45.8% (> 40%)"),
            ScoreFactor(label="Төлөлтийн түүх", impact="negative", detail="1 зээл хугацаа хэтэрсэн"),
        ],
        recommendation="request_info" if risk == "medium" else "approve",
    )


def stamped(a: Assessment) -> Assessment:
    a.statement_ids = []
    a.alert_ids = ["agent-score-1040"]
    a.info_fetched = {"zms": "2026-11-05 14:15"}
    return a


def khur_info() -> InfoFetchResult:
    """A pull whose raw rows carry a full register and protected attributes (must never reach the model)."""
    return InfoFetchResult(
        source="khur",
        fetched_at="2026-11-05 14:20",
        subject=InfoSubject(full_name="Батсүх Номин", register_masked="УБ****78"),
        summary=[
            InfoSummaryItem(label="Нас", value="34"),
            InfoSummaryItem(label="Хүйс", value="эм"),
            InfoSummaryItem(label="Сарын орлого (НДШ)", value="2,100,000₮", tone="success"),
        ],
        sections=[
            InfoSection(
                title="Гэр бүл",
                columns=["Хамаарал", "Регистр", "Төрсөн огноо"],
                rows=[["Эхнэр", FULL_REGISTER, "1990-01-01"]],
            )
        ],
        income=2_100_000,
    )


def services() -> AgentServices:
    apps = AsyncMock(spec=IApplicationService)
    apps.get.return_value = ApplicationDetail(application=application(), applicant=applicant())
    apps.search.return_value = [
        ApplicationSummary(
            id=1040,
            applicant_id=7,
            applicant_name="Батсүх Номин",
            loan_type="consumer",
            amount=12_000_000,
            term_months=24,
            status="in_review",
            submitted_at=date(2026, 10, 22),
        )
    ]
    cases = AsyncMock(spec=ICaseService)
    cases.progress.return_value = progress()
    cases.raise_alerts.side_effect = lambda _id, alerts: alerts
    cases.save_assessment.side_effect = stamped
    cases.applicant.return_value = CaseApplicant(application_id=1040, history=[], info={"khur": khur_info()})
    decided = progress()
    decided.current_step, decided.state = "decision", "rejected"
    cases.record_decision.return_value = DecisionOutcome(
        assessment=Assessment(
            application_id=1040,
            recommendation="request_info",
            score=610,
            risk_level="medium",
            dti=45.8,
            factors=score().factors,
            summary="…",
            generated_at=datetime(2026, 11, 5, 6, 0, tzinfo=UTC),
            decision=DecisionRecord(decision="reject", at=datetime(2026, 11, 6, 2, 0, tzinfo=UTC), comment="DTI өндөр"),
        ),
        progress=decided,
    )
    scoring = MagicMock(spec=IScoringService)
    scoring.score.return_value = score()
    statements = AsyncMock(spec=IStatementService)
    statements.list_for_case.return_value = []
    statements.transactions.return_value = []
    portfolio = AsyncMock(spec=IPortfolioService)
    portfolio.stats.return_value = PortfolioStats(
        months=["2026-05"], disbursed_mln=[1200.0], counts=[40], npl_pct=[2.1]
    )
    return AgentServices(applications=apps, cases=cases, scoring=scoring, statements=statements, portfolio=portfolio)


def alert_ids(alerts: list[Alert]) -> list[str]:
    return [a.id for a in alerts]
