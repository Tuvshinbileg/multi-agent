"""Credit Analyst (docs/agent-design.md §2 #2): all case evidence → recommendation, summary, agent alerts.

Score, DTI, factors and income checks come from ScoringService; the model only picks a recommendation that is at
least as cautious as the score's, writes the summary and may add risk signals. Policy Guard runs last.
"""

from src.domain.modules.agents.entity import CreditAnalysis, Evidence, PolicyCheck
from src.domain.modules.agents.explain import (
    agent_alert_id,
    info_evidence,
    policy_alert,
    score_alert,
    score_summary,
    statement_evidence,
)
from src.domain.modules.agents.policy_rules import CAUTION, check_policy, floor_recommendation
from src.domain.modules.agents.privacy import text_problems
from src.domain.modules.agents.service import ICreditAnalyst
from src.domain.modules.case.entity import Alert
from src.domain.shared.codes import DECISIONS
from src.infra.agent.specialists import prompts
from src.infra.agent.specialists.facts import (
    CaseFacts,
    CaseServices,
    credit_payload,
    load_case_facts,
)
from src.infra.agent.specialists.graph import Specialist, SpecialistAgent, SpecialistState, build_graph, loaded
from src.infra.agent.specialists.schemas import AlertDraft, CreditAnalysisOut

MAX_AGENT_ALERTS = 3


def alert_problems(prefix: str, a: AlertDraft, allowed: set[float]) -> list[str]:
    out = text_problems(f"{prefix}.title", a.title, allowed)
    if a.detail:
        out += text_problems(f"{prefix}.detail", a.detail, allowed)
    for i, e in enumerate(a.evidence):
        out += text_problems(f"{prefix}.evidence[{i}]", e, allowed)
    return out


def alert_texts(alerts: list[Alert]) -> list[str]:
    return [t for a in alerts for t in (a.title, a.detail or "", *a.evidence)]


class CreditSpecialist(Specialist[CreditAnalysisOut]):
    name = "credit_analyst_graph"
    schema = CreditAnalysisOut
    system = prompts.CREDIT_ANALYST

    async def load(self, state: SpecialistState, services: CaseServices) -> SpecialistState:
        facts = await load_case_facts(services, state["application_id"])
        return loaded(facts, credit_payload(facts))

    def validate(self, draft: CreditAnalysisOut, state: SpecialistState) -> list[str]:
        facts: CaseFacts = state["facts"]
        allowed = state["allowed"]
        floor = facts.score.recommendation
        problems: list[str] = []
        if CAUTION[draft.recommendation] < CAUTION[floor]:
            problems.append(f"recommendation: скорын саналаас («{DECISIONS[floor]}») зөөлөн санал өгч болохгүй.")
        problems += text_problems("summary", draft.summary, allowed)
        for i, a in enumerate(draft.alerts[:MAX_AGENT_ALERTS]):
            problems += alert_problems(f"alerts[{i}]", a, allowed)
        return problems

    def finish(self, draft: CreditAnalysisOut | None, state: SpecialistState) -> CreditAnalysis:
        facts: CaseFacts = state["facts"]
        allowed = state["allowed"]
        sc, app_id = facts.score, facts.application_id
        recommendation = floor_recommendation(draft.recommendation, sc.recommendation) if draft else sc.recommendation
        summary = score_summary(sc)
        model_alerts: list[Alert] = []
        if draft is not None:
            if draft.summary.strip() and not text_problems("summary", draft.summary, allowed):
                summary = draft.summary.strip()
            for a in draft.alerts[:MAX_AGENT_ALERTS]:
                if alert_problems("alert", a, allowed):
                    continue  # dropped: the officer only sees signals grounded in the facts
                model_alerts.append(
                    Alert(
                        id=agent_alert_id("credit", app_id, a.title),
                        severity=a.severity,
                        title=a.title.strip(),
                        detail=a.detail,
                        evidence=list(a.evidence),
                        source="agent",
                    )
                )
        alerts = {x.id: x for x in [*score_alert(app_id, sc), *model_alerts]}
        evidence = [
            Evidence(source="application", ref=f"Хүсэлт #{app_id}"),
            Evidence(source="score_model", ref="Скоринг загвар, DTI дүрэм"),
            *(info_evidence(i) for i in facts.info.values()),
            *(statement_evidence(st) for st in facts.statements),
        ]
        return CreditAnalysis(
            recommendation=recommendation,
            factors=list(sc.factors),  # always the scoring model's, never the model's
            summary=summary,
            evidence=evidence,
            alerts=list(alerts.values()),
        )

    def guard(self, state: SpecialistState) -> SpecialistState:
        facts: CaseFacts = state["facts"]
        analysis: CreditAnalysis = state["result"]
        pf = facts.policy_facts()
        pf.assessed, pf.recommendation = True, None  # checking the recommendation itself
        check = check_policy(pf, analysis.recommendation, [analysis.summary, *alert_texts(analysis.alerts)])
        analysis.alerts = [a for a in analysis.alerts if a.id != f"agent-policy-{facts.application_id}"]
        analysis.alerts += policy_alert(facts.application_id, check)
        return {"policy": check, "result": analysis}


CREDIT_ANALYST_GRAPH = build_graph(CreditSpecialist())


class CreditAnalyst(SpecialistAgent, ICreditAnalyst):
    """Read-only: persisting the assessment / alerts is the caller's job (orchestrator tool, case service)."""

    graph = CREDIT_ANALYST_GRAPH
    run_name = "credit_analyst"

    async def run(self, application_id: int) -> tuple[CreditAnalysis, PolicyCheck]:
        """The analysis and the Policy Guard verdict on it (the verdict is also an alert when not `pass`)."""
        out = await self._run(application_id)
        return out["result"], out.get("policy") or PolicyCheck(status="pass")
