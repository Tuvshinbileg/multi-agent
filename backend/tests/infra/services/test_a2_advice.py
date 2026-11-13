"""AdviceService: LLM path with a fake chat model, privacy of the model payload, rule fallback (= frontend mock)."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_openai import ChatOpenAI

from src.domain.modules.agents.entity import AdviceRequest
from src.domain.shared.exceptions import ExternalServiceError
from src.domain.shared.register import REGISTER_RE
from src.infra.adapters.llm.factory import (
    LlmConfig,
    make_chat_model,
    structured_method,
    system_message,
    tool_choice_none,
)
from src.infra.services.advice_service import AdviceService, rule_advice, sanitize

FIXTURES = Path(__file__).parents[2] / "contract" / "fixtures"
NOW = datetime(2026, 11, 5, 14, 58, tzinfo=UTC)

GOOD_ANSWER = {
    "verdict": "caution",
    "headline": "Орлого баталгаажаагүй",
    "summary": "НДШ-ийн бүртгэлгүй. УБ95031412 гэж бичсэн ч далдлагдана.",
    "points": [{"label": "Тогтмол орлого", "detail": "НДШ төлөгдөөгүй.", "tone": "warning"}],
    "recommendations": ["Дансны хуулга авах"],
}


class RecordingChatModel(BaseChatModel):
    """Fake chat model: returns canned answers (or raises) and records every message list it was sent."""

    answers: list[Any]
    calls: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "recording-fake"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(messages)
        answer = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=answer))])

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages, stop)


def model(*answers: Any) -> RecordingChatModel:
    return RecordingChatModel(answers=list(answers), calls=[])


def khur_request_like_frontend() -> dict[str, Any]:
    """What InfoFetch.tsx adviceData() sends for ХУР: birth date already turned into «Нас», gender kept."""
    return {
        "summary": [
            {"label": "Нас", "value": "33"},
            {"label": "Хүйс", "value": "Эмэгтэй"},
            {"label": "Төрсөн огноо", "value": "1993-04-28"},
            {"label": "НДШ-ээр тооцсон цалин", "value": "Мэдээлэлгүй", "tone": "warning"},
        ],
        "sections": [
            {
                "title": "Нийгмийн даатгалын шимтгэл (сүүлийн 6 сар)",
                "columns": ["Сар", "Ажил олгогч", "Цалин", "НДШ"],
                "rows": [],
                "empty": "Сүүлийн 6 сард шимтгэл төлөгдөөгүй (хувиараа эсвэл бизнес эрхлэгч).",
            },
            {
                "title": "Гэр бүл",
                "columns": ["Хамаарал", "Gender", "Age"],
                "rows": [["Эхнэр", "Эмэгтэй", "31"]],
            },
            {"title": "Тээврийн хэрэгсэл", "columns": ["Марк"], "rows": [], "empty": "Бүртгэлгүй."},
            {"title": "Үл хөдлөх хөрөнгө", "columns": ["Төрөл"], "rows": [], "empty": "Бүртгэлгүй."},
        ],
        # Keys in English / other spellings, any case, nested.
        "AGE": 33,
        "Birth_Date": "1993-04-28",
        "profile": {"gender": "female", "Date of Birth": "1993-04-28", "Sex": "F", "note": "Регистр СХ93042863"},
        "dob": "1993-04-28",
    }


def sent_text(m: RecordingChatModel) -> str:
    return "\n".join(str(msg.content) for msgs in m.calls for msg in msgs)


async def test_protected_attributes_and_register_never_reach_the_model() -> None:
    m = model(json.dumps(GOOD_ANSWER, ensure_ascii=False))
    request = AdviceRequest(kind="khur", data=khur_request_like_frontend(), subject="СХ93042863", application_id=1040)
    await AdviceService(m, clock=lambda: NOW).advise(request)

    assert len(m.calls) == 1
    text = sent_text(m)
    human = str(m.calls[0][-1].content)
    payload = json.loads(human.split("\n", 2)[2])
    # Values of protected attributes are gone ...
    for value in ("33", "Эмэгтэй", "1993-04-28", "female", "31"):
        assert value not in human, value
    # ... and so are their keys / labels / columns, in any language or case.
    lowered = json.dumps(payload, ensure_ascii=False).casefold()
    for key in ("нас", "хүйс", "төрсөн огноо", "age", "gender", "birth", "sex", "dob"):
        assert f'"{key}' not in lowered, key
    assert "СХ93042863" not in text
    assert not any(REGISTER_RE.match(tok.strip('".,:')) for tok in text.split())
    assert "СХ****63" in payload["profile"]["note"]
    # The data the advice is about survives.
    assert payload["summary"] == [{"label": "НДШ-ээр тооцсон цалин", "value": "Мэдээлэлгүй", "tone": "warning"}]
    assert payload["sections"][1]["columns"] == ["Хамаарал"] and payload["sections"][1]["rows"] == [["Эхнэр"]]


async def test_model_answer_becomes_advice_with_register_masked() -> None:
    m = model("Энэ бол дүгнэлт:\n```json\n" + json.dumps(GOOD_ANSWER, ensure_ascii=False) + "\n```")
    advice = await AdviceService(m, clock=lambda: NOW).advise(AdviceRequest(kind="khur", data={"summary": []}))
    assert advice.verdict == "caution" and advice.headline == "Орлого баталгаажаагүй"
    assert "УБ95031412" not in advice.summary and "УБ****12" in advice.summary
    assert advice.points[0].tone == "warning" and advice.generated_at == NOW


def advice_fixture() -> dict[str, Any]:
    fx: dict[str, Any] = json.loads((FIXTURES / "advice_200.json").read_text(encoding="utf-8"))
    return fx


def advice_json(advice: Any) -> dict[str, Any]:
    return {
        "verdict": advice.verdict,
        "headline": advice.headline,
        "summary": advice.summary,
        "points": [{"label": p.label, "detail": p.detail, "tone": p.tone} for p in advice.points],
        "recommendations": advice.recommendations,
    }


@pytest.mark.parametrize(
    "answer",
    [
        RuntimeError("anthropic down"),
        TimeoutError(),
        "not json at all",
        json.dumps({**GOOD_ANSWER, "verdict": "maybe"}),
        json.dumps({**GOOD_ANSWER, "points": []}),
    ],
)
async def test_model_failure_falls_back_to_mock_rules(answer: Any) -> None:
    fx = advice_fixture()
    req = fx["request"]
    advice = await AdviceService(model(answer), clock=lambda: NOW).advise(
        AdviceRequest(kind=req["kind"], data=req["data"])
    )
    expected = {k: v for k, v in fx["body"].items() if k != "generated_at"}
    assert advice_json(advice) == expected


async def test_no_model_uses_rules_and_bad_data_is_external_error() -> None:
    service = AdviceService(None, clock=lambda: NOW)
    fx = advice_fixture()
    advice = await service.advise(AdviceRequest(kind="zms", data=fx["request"]["data"]))
    assert advice.verdict == "negative"
    with pytest.raises(ExternalServiceError):
        await service.advise(AdviceRequest(kind="statement", data={"nothing": "useful"}))


def test_rules_khur_and_statement_like_frontend() -> None:
    khur = rule_advice("khur", sanitize(khur_request_like_frontend()))
    assert khur["verdict"] == "caution" and khur["headline"] == "Албан орлого ХУР-аар баталгаажаагүй"
    assert khur["recommendations"][-1] == "Барьцаа эсвэл батлан даагч шаардах"

    pension = rule_advice(
        "khur",
        {
            "summary": [{"label": "Сарын тэтгэвэр", "value": "950,000₮"}],
            "sections": [
                {"title": "Тэтгэврийн олголт (сүүлийн 6 сар)", "columns": [], "rows": [[]] * 6},
                {"title": "Тээврийн хэрэгсэл", "columns": [], "rows": [["x"]]},
                {"title": "Үл хөдлөх хөрөнгө", "columns": [], "rows": []},
            ],
        },
    )
    assert pension["verdict"] == "positive"
    assert pension["points"][0].detail == "Сүүлийн 6 сар тасралтгүй тэтгэвэр авсан, сард 950,000₮."
    assert pension["points"][1].detail == "1 тээврийн хэрэгсэл бүртгэлтэй."

    statement = rule_advice(
        "statement",
        {
            "avg_inflow": 3_000_000,
            "avg_outflow": 2_000_000,
            "loan_payments": 300_000,
            "balance_trend": [{"balance": 1_500_000}, {"balance": 2_000_000}],
            "outflow_by_category": [],
            "salary": {"employer": "Юнител ХХК", "amount": 3_000_000},
            "period_from": "2026-05-01",
            "period_to": "2026-10-31",
            "transaction_count": 120,
        },
    )
    # DTI cap 3M*45% - 300k = 1.05M; free cash 1M → capacity 1M.
    assert statement["verdict"] == "positive"
    assert statement["headline"] == "Сард 1,000,000₮ хүртэлх төлөлт даах боломжтой"
    assert "DTI 45%-иар 1,050,000₮ хүртэл" in statement["summary"]


def test_chat_model_factory_needs_a_key() -> None:
    # Advice uses the shared factory; no key (None, empty or blank) → None → rule-based advice.
    for key in (None, "", "  "):
        assert make_chat_model(LlmConfig(provider="anthropic", api_key=key), "claude-sonnet-5-5") is None
        assert make_chat_model(LlmConfig(provider="aiand", api_key=key), "deepseek-ai/x") is None
    built = make_chat_model(
        LlmConfig(provider="anthropic", api_key="sk-test"), "claude-sonnet-5-5", temperature=0, max_tokens=1500
    )
    assert isinstance(built, ChatAnthropic) and built.model == "claude-sonnet-5-5"
    assert built.temperature == 0 and built.max_tokens == 1500


def test_aiand_model_is_openai_compatible() -> None:
    cfg = LlmConfig(provider="aiand", api_key="sk-test", base_url="https://api.aiand.com/v1", reasoning_effort="low")
    model = make_chat_model(cfg, "deepseek-ai/deepseek-v4.1-flash-1017", max_tokens=1500)
    assert isinstance(model, ChatOpenAI)
    assert model.model_name == "deepseek-ai/deepseek-v4.1-flash-1017"
    assert model.openai_api_base == "https://api.aiand.com/v1"
    assert model.reasoning_effort == "low" and model.max_tokens == 1500
    # Provider differences stay inside the factory module.
    assert system_message(model, "P", "N").content == "P\n\nN"
    assert tool_choice_none(model) == "none"
    assert structured_method(model) == "function_calling"
    analyst = make_chat_model(cfg, "deepseek-ai/deepseek-v4.1-flash-1017", reasoning_effort="high")
    assert isinstance(analyst, ChatOpenAI) and analyst.reasoning_effort == "high"


def test_anthropic_keeps_cache_breakpoint() -> None:
    model = make_chat_model(LlmConfig(provider="anthropic", api_key="sk-test"), "claude-sonnet-5-5")
    assert model is not None
    blocks = system_message(model, "P", "N").content
    assert isinstance(blocks, list) and blocks[0]["cache_control"] == {"type": "ephemeral"}  # type: ignore[index]
    assert tool_choice_none(model) == {"type": "none"}
    assert structured_method(model) == "json_schema"
