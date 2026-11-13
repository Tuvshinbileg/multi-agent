"""Without a model (no LLM_API_KEY) or when the model call fails, specialists answer with their code texts."""

from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.outputs import ChatResult

from src.domain.modules.agents.explain import score_summary
from src.domain.modules.scoring.scoring_service import ScoringService
from src.infra.agent.specialists import ClarificationDrafter, CreditAnalyst, EvidenceAnalyst
from tests.infra.agent.specialists.conftest import APP_ID, Case


class BrokenModel(BaseChatModel):
    """Every call fails like a network / auth error would."""

    calls: list[int] = []

    @property
    def _llm_type(self) -> str:
        return "broken"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "BrokenModel":  # type: ignore[override]
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kw: Any) -> ChatResult:
        self.calls.append(1)
        raise ConnectionError("api down")


@pytest.mark.parametrize("model", [None, "broken"])
async def test_credit_analyst_falls_back_to_the_score(case: Case, model: str | None) -> None:
    llm = BrokenModel(calls=[]) if model else None
    analysis, policy = await CreditAnalyst(model=llm, **case.kwargs()).run(APP_ID)
    sc = ScoringService().score(case.application, case.applicant)
    assert analysis.recommendation == sc.recommendation
    assert analysis.factors == sc.factors
    assert analysis.summary == score_summary(sc)
    assert policy.status in ("pass", "warn", "fail")
    if llm is not None:
        assert len(llm.calls) == 1  # no retry after a failed call


async def test_evidence_analyst_falls_back_to_source_facts(case: Case) -> None:
    findings = await EvidenceAnalyst(model=None, **case.kwargs()).analyze("statement", APP_ID)
    assert findings.findings and findings.findings[0].startswith("Сарын дундаж орлого")
    assert findings.alerts == []


async def test_drafter_falls_back_to_rule_questions(case: Case) -> None:
    draft = await ClarificationDrafter(model=None, **case.kwargs()).draft(APP_ID)
    assert draft.questions and draft.message_draft


def test_payload_has_no_null_literals() -> None:
    from src.infra.agent.specialists.facts import NO_DATA, dumps

    text = dumps({"income": {"statement": None, "khur": None}, "rows": [None, 1]})
    assert "null" not in text and text.count(NO_DATA) == 3
