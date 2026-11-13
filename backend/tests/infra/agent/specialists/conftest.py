"""Fixtures for the specialist agents: a recording structured-output fake model and an AsyncMock case."""

import json
from collections.abc import Sequence
from datetime import date
from typing import Any
from unittest.mock import AsyncMock

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationSummary
from src.domain.modules.application.service import ApplicationDetail, IApplicationService
from src.domain.modules.case.entity import Alert
from src.domain.modules.case.service import CaseApplicant, ICaseService
from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.scoring.scoring_service import ScoringService
from src.domain.modules.statement.entity import (
    BalancePoint,
    CategoryAmount,
    MonthlyFlow,
    Salary,
    SourceAmount,
    StatementAnalysis,
    StatementFlag,
    Transaction,
)
from src.domain.modules.statement.service import IStatementService
from src.domain.shared.exceptions import NotFoundError
from src.infra.agent.specialists.facts import CaseServices

FULL_REGISTER = "УБ12345678"
SECRET_LINE = "ТЭМДЭГ-ГҮЙЛГЭЭ-7731"  # a transaction description: must never reach the model
BIRTH_DATE = "1990-12-09"
APP_ID = 1044


def structured(**args: Any) -> AIMessage:
    """What a tool-calling model returns for with_structured_output (the schema is the only bound tool)."""
    return AIMessage(content="", tool_calls=[{"name": "__schema__", "args": args, "id": "c1", "type": "tool_call"}])


class RecordingModel(BaseChatModel):
    """Replays scripted answers; records every prompt. Fills in the bound schema's tool name."""

    script: list[AIMessage]
    log: dict[str, Any] = Field(default_factory=lambda: {"i": 0, "requests": []})
    tool_name: str = ""

    @property
    def _llm_type(self) -> str:
        return "recording"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "RecordingModel":  # type: ignore[override]
        tool = tools[0]
        name = tool.__name__ if isinstance(tool, type) else str(tool)
        return self.model_copy(update={"tool_name": name})

    def _generate(
        self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kw: Any
    ) -> ChatResult:
        self.log["requests"].append(messages)
        i = self.log["i"]
        self.log["i"] = i + 1
        msg = self.script[min(i, len(self.script) - 1)]
        if msg.tool_calls:
            msg = AIMessage(content="", tool_calls=[{**msg.tool_calls[0], "name": self.tool_name}])
        return ChatResult(generations=[ChatGeneration(message=msg)])

    @property
    def requests(self) -> list[list[BaseMessage]]:
        return self.log["requests"]  # type: ignore[no-any-return]

    def sent_text(self) -> str:
        return "\n".join(str(m.content) for req in self.requests for m in req)

    def payload(self, i: int = 0) -> dict[str, Any]:
        return json.loads(str(self.requests[i][1].content))  # type: ignore[no-any-return]


def make_application(**kw: Any) -> Application:
    base: dict[str, Any] = {
        "id": APP_ID,
        "applicant_id": 7,
        "loan_type": "consumer",
        "amount": 8_000_000,
        "term_months": 24,
        "status": "in_review",
        "submitted_at": date(2026, 10, 23),
        "employment_type": "salaried",
        "monthly_income": 2_800_000,
    }
    return Application(**{**base, **kw})


def make_applicant(**kw: Any) -> Applicant:
    base: dict[str, Any] = {
        "id": 7,
        "last_name": "Мөнхбат",
        "first_name": "Хулан",
        "register_masked": "УБ****78",
        "phone": "99112233",
        "employment_type": "salaried",
        "monthly_income": 2_800_000,
        "customer_since": date(2020, 11, 5),
        "active_loans": 1,
        "overdue_loans": 0,
    }
    return Applicant(**{**base, **kw})


def khur_info(income: int | None = 2_800_000) -> InfoFetchResult:
    return InfoFetchResult(
        source="khur",
        fetched_at="2026-11-05 14:58",
        subject=InfoSubject(full_name="Мөнхбат Хулан", register_masked="УБ****78"),
        summary=[
            InfoSummaryItem(label="Төрсөн огноо", value=BIRTH_DATE),
            InfoSummaryItem(label="Хүйс", value="Эмэгтэй"),
            InfoSummaryItem(label="Нас", value="35"),
            InfoSummaryItem(label="Оршин суугаа хаяг", value="Улаанбаатар, Баянгол дүүрэг"),
            InfoSummaryItem(label="НДШ-ээр тооцсон цалин", value="2,800,000₮"),
        ],
        sections=[
            InfoSection(
                title="Нийгмийн даатгалын шимтгэл (сүүлийн 6 сар)",
                columns=["Сар", "Ажил олгогч", "Цалин", "НДШ", "Төрсөн огноо"],
                rows=[["2026-05", "Юнител ХХК", "2,800,000₮", "322,000₮", BIRTH_DATE]],
            ),
            InfoSection(title="Бусад", columns=["Тэмдэглэл"], rows=[[f"Регистр {FULL_REGISTER} бүртгэлтэй"]]),
        ],
        income=income,
        application_id=APP_ID,
    )


def zms_info() -> InfoFetchResult:
    return InfoFetchResult(
        source="zms",
        fetched_at="2026-11-05 14:15",
        subject=InfoSubject(full_name="Мөнхбат Хулан", register_masked="УБ****78"),
        summary=[
            InfoSummaryItem(label="Идэвхтэй зээл", value="1"),
            InfoSummaryItem(label="Хугацаа хэтэрсэн", value="0"),
            InfoSummaryItem(label="Нийт үлдэгдэл", value="4,500,000₮"),
        ],
        sections=[],
        application_id=APP_ID,
    )


def statement(salary: int = 2_800_000) -> StatementAnalysis:
    return StatementAnalysis(
        id="st-1",
        bank="khan",
        file_name="khan.pdf",
        period_from="2026-05-01",
        period_to="2026-10-31",
        avg_inflow=3_000_000,
        avg_outflow=2_400_000,
        avg_balance=900_000,
        salary=Salary(employer="Юнител ХХК", amount=salary),
        loan_payments=450_000,
        transaction_count=120,
        monthly=[MonthlyFlow(month="2026-10", inflow=3_000_000, outflow=2_400_000)],
        balance_trend=[BalancePoint(date="2026-10-31", balance=850_000)],
        outflow_by_category=[
            CategoryAmount(category="Мөрийтэй тоглоом", amount=120_000),
            CategoryAmount(category="Зээлийн төлөлт", amount=450_000),
        ],
        inflow_by_source=[SourceAmount(source="Цалин", amount=2_800_000)],
        flags=[StatementFlag(label="Мөрийтэй тоглоомын гүйлгээ илэрсэн", tone="danger", transaction_ids=["t1"])],
        transactions=[
            Transaction(
                id="t1",
                date="2026-10-02",
                description=SECRET_LINE,
                category="Мөрийтэй тоглоом",
                amount=-120_000,
                balance=850_000,
            ),
        ],
        application_id=APP_ID,
    )


def rule_alert() -> Alert:
    return Alert(
        id=f"rule-active-{APP_ID}",
        severity="warning",
        title="2 идэвхтэй зээлтэй",
        detail="Нийт өрийн ачааллыг ЗМС-ээс шалгана уу.",
        source="rule",
        applicant_tab="zms",
    )


class Case:
    """AsyncMock services around one case; tweak attributes before building services()."""

    def __init__(self) -> None:
        self.application = make_application()
        self.applicant = make_applicant()
        self.info: dict[str, InfoFetchResult] = {"zms": zms_info(), "khur": khur_info()}
        self.statements = [statement()]
        self.alerts = [rule_alert()]
        self.assessment: Any = None
        self.history = [
            ApplicationSummary(
                id=958,
                applicant_id=7,
                applicant_name="Мөнхбат Хулан",
                loan_type="salary",
                amount=4_000_000,
                term_months=12,
                status="approved",
                submitted_at=date(2025, 11, 3),
            ),
        ]
        self.scoring = ScoringService()

    def services(self) -> CaseServices:
        apps = AsyncMock(spec=IApplicationService)
        apps.get.return_value = ApplicationDetail(application=self.application, applicant=self.applicant)
        cases = AsyncMock(spec=ICaseService)
        cases.applicant.return_value = CaseApplicant(application_id=APP_ID, history=self.history, info=self.info)  # type: ignore[arg-type]
        cases.alerts.return_value = self.alerts
        if self.assessment is None:
            cases.assessment.side_effect = NotFoundError("Кейс үнэлэгдээгүй.")
        else:
            cases.assessment.return_value = self.assessment
        st = AsyncMock(spec=IStatementService)
        st.list_for_case.return_value = self.statements
        return CaseServices(applications=apps, cases=cases, statements=st, scoring=self.scoring)

    def kwargs(self) -> dict[str, Any]:
        s = self.services()
        return {"applications": s.applications, "cases": s.cases, "statements": s.statements, "scoring": s.scoring}


@pytest.fixture
def case() -> Case:
    return Case()


def assert_model_safe(model: RecordingModel) -> None:
    """Nothing personal or protected went to the model."""
    text = model.sent_text()
    assert FULL_REGISTER not in text
    assert SECRET_LINE not in text
    assert BIRTH_DATE not in text
    for word in ("Хүйс", "Эмэгтэй", "Төрсөн огноо", '"Нас"', "Мөнхбат", "99112233"):
        assert word not in text, word
    import re

    from src.domain.shared.register import REGISTER_RE

    unanchored = re.compile(REGISTER_RE.pattern.strip("^$"))
    assert not unanchored.search(text)
