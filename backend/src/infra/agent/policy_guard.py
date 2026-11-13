"""Policy Guard (docs/agent-design.md §2 #5), code only for now (Phase 3 adds policy-document RAG + an LLM node).

Called before `record_decision` (the officer's decision) or with no decision to check the AI's current
recommendation. Never blocks: the orchestrator shows `warn` / `fail` and the officer decides.
"""

from src.domain.modules.agents.entity import PolicyCheck
from src.domain.modules.agents.policy_rules import check_policy
from src.domain.modules.agents.service import IPolicyGuard
from src.domain.modules.application.service import IApplicationService
from src.domain.modules.case.service import ICaseService
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.service import IStatementService
from src.domain.shared.codes import Decision
from src.infra.agent.specialists.facts import CaseServices, load_case_facts


class PolicyGuard(IPolicyGuard):
    def __init__(
        self,
        applications: IApplicationService,
        cases: ICaseService,
        statements: IStatementService,
        scoring: IScoringService,
    ) -> None:
        self._services = CaseServices(applications=applications, cases=cases, statements=statements, scoring=scoring)

    async def check(self, application_id: int, decision: Decision | None = None) -> PolicyCheck:
        facts = await load_case_facts(self._services, application_id)
        pf = facts.policy_facts()
        texts: list[str] = []
        if facts.assessment is not None:
            texts.append(facts.assessment.summary)
        texts += [t for a in facts.alerts if a.source == "agent" for t in (a.title, a.detail or "", *a.evidence)]
        if decision is None:
            # Checking the AI's own recommendation: no "differs from the recommendation" finding.
            decision = pf.recommendation or facts.score.recommendation
            pf.recommendation = None
        return check_policy(pf, decision, texts)
