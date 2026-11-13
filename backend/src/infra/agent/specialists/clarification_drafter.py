"""Clarification Drafter (docs/agent-design.md §2 #4): open discrepancies and risks → questions for the borrower
and a request draft the officer edits. Falls back to rule-made questions when the model's draft can't be used.
"""

from typing import Any

from src.domain.modules.agents.entity import ClarificationDraft
from src.domain.modules.agents.explain import fallback_message, fallback_questions
from src.domain.modules.agents.privacy import text_problems
from src.domain.modules.agents.service import IClarificationDrafter
from src.infra.agent.specialists import prompts
from src.infra.agent.specialists.facts import (
    CaseFacts,
    CaseServices,
    alert_json,
    application_json,
    income_json,
    load_case_facts,
    safe,
    score_json,
)
from src.infra.agent.specialists.graph import Specialist, SpecialistAgent, SpecialistState, build_graph, loaded
from src.infra.agent.specialists.schemas import ClarificationDraftOut

MAX_QUESTIONS = 6


def clarification_payload(f: CaseFacts) -> dict[str, Any]:
    open_alerts = [a for a in f.alerts if a.resolution is None]
    return safe(
        {
            "application": application_json(f.application),
            "assessment": {
                "recommendation": f.assessment.recommendation if f.assessment else f.score.recommendation,
                "summary": f.assessment.summary if f.assessment else None,
                "negative_factors": [x for x in score_json(f.score)["factors"] if x["impact"] == "negative"],
            },
            "income": income_json(f.application.monthly_income, f.income_checks),
            "open_alerts": [alert_json(a) for a in open_alerts],
            "evidence_on_file": {
                "zms": "zms" in f.info,
                "khur": "khur" in f.info,
                "statement": bool(f.statements),
            },
        }
    )


class ClarificationSpecialist(Specialist[ClarificationDraftOut]):
    name = "clarification_graph"
    schema = ClarificationDraftOut
    system = prompts.CLARIFICATION_DRAFTER

    async def load(self, state: SpecialistState, services: CaseServices) -> SpecialistState:
        facts = await load_case_facts(services, state["application_id"])
        return loaded(facts, clarification_payload(facts))

    def validate(self, draft: ClarificationDraftOut, state: SpecialistState) -> list[str]:
        allowed = state["allowed"]
        problems: list[str] = []
        if not [q for q in draft.questions if q.strip()]:
            problems.append("questions: дор хаяж нэг асуулт бич.")
        for i, q in enumerate(draft.questions[:MAX_QUESTIONS]):
            problems += text_problems(f"questions[{i}]", q, allowed)
        problems += text_problems("message_draft", draft.message_draft, allowed)
        return problems

    def finish(self, draft: ClarificationDraftOut | None, state: SpecialistState) -> ClarificationDraft:
        f: CaseFacts = state["facts"]
        allowed = state["allowed"]
        questions: list[str] = []
        message = ""
        if draft is not None:
            questions = [
                q.strip() for q in draft.questions[:MAX_QUESTIONS] if q.strip() and not text_problems("q", q, allowed)
            ]
            if draft.message_draft.strip() and not text_problems("m", draft.message_draft, allowed):
                message = draft.message_draft.strip()
        if not questions:
            questions = fallback_questions(f.application.monthly_income, f.income_checks, f.alerts, bool(f.statements))
        if not message:
            message = fallback_message(questions)
        return ClarificationDraft(questions=questions, message_draft=message)


CLARIFICATION_GRAPH = build_graph(ClarificationSpecialist())


class ClarificationDrafter(SpecialistAgent, IClarificationDrafter):
    graph = CLARIFICATION_GRAPH
    run_name = "clarification_drafter"

    async def draft(self, application_id: int) -> ClarificationDraft:
        result: ClarificationDraft = (await self._run(application_id))["result"]
        return result
