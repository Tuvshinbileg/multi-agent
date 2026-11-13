"""Evidence Analyst (docs/agent-design.md §2 #3): one source (ЗМС, ХУР or the latest statement) → findings, checks,
agent alerts. It sees statement aggregates and flags, never the transaction lines; alerts point at lines with
DocFocus filters only.
"""

from dataclasses import dataclass
from typing import Any

from src.domain.modules.agents.entity import Evidence, EvidenceFindings
from src.domain.modules.agents.explain import agent_alert_id, info_evidence, statement_evidence
from src.domain.modules.agents.privacy import text_problems
from src.domain.modules.agents.service import IEvidenceAnalyst
from src.domain.modules.case.entity import Alert
from src.domain.modules.statement.entity import DocFocus, StatementAnalysis
from src.domain.shared.codes import DTI_LIMIT, INFO_SOURCES, AdviceKind
from src.domain.shared.exceptions import NotFoundError
from src.infra.agent.specialists import prompts
from src.infra.agent.specialists.credit_analyst import alert_problems
from src.infra.agent.specialists.facts import (
    CaseFacts,
    CaseServices,
    application_json,
    income_json,
    info_json,
    load_case_facts,
    safe,
    statement_json,
)
from src.infra.agent.specialists.graph import Specialist, SpecialistAgent, SpecialistState, build_graph, loaded
from src.infra.agent.specialists.schemas import EvidenceAlertDraft, EvidenceFindingsOut

MAX_ITEMS = 5
MAX_AGENT_ALERTS = 3


@dataclass(kw_only=True, slots=True)
class EvidenceBundle:
    kind: AdviceKind
    facts: CaseFacts
    payload: dict[str, Any]  # sanitized, what the model saw
    statement: StatementAnalysis | None
    evidence: Evidence


def statement_derived(st: StatementAnalysis) -> dict[str, Any]:
    """Figures the model may want to cite, computed here so it never has to."""
    return {
        "free_cash": st.avg_inflow - st.avg_outflow,
        "loan_share_pct": round(st.loan_payments / st.avg_inflow * 100) if st.avg_inflow else None,
    }


def categories_of(st: StatementAnalysis | None) -> set[str]:
    if st is None:
        return set()
    return {c.category for c in st.outflow_by_category} | {s.source for s in st.inflow_by_source}


async def load_bundle(services: CaseServices, kind: AdviceKind, application_id: int) -> EvidenceBundle:
    facts = await load_case_facts(services, application_id, with_assessment=False)
    statement: StatementAnalysis | None = None
    if kind == "statement":
        if not facts.statements:
            raise NotFoundError("Кейсэд дансны хуулга шинжлэгдээгүй байна.")
        statement = facts.statements[0]  # newest first
        source: dict[str, Any] = {**statement_json(statement), "derived": statement_derived(statement)}
        evidence = statement_evidence(statement)
    else:
        info = facts.info.get(kind)
        if info is None:
            raise NotFoundError(f"Кейсэд {INFO_SOURCES[kind]['label']}-ийн мэдээлэл татагдаагүй байна.")
        source = info_json(info)
        evidence = info_evidence(info)
    payload = safe(
        {
            "kind": kind,
            "application": application_json(facts.application),
            "dti": {"value": facts.score.dti, "limit": DTI_LIMIT},
            "income": income_json(facts.application.monthly_income, facts.income_checks),
            "source": source,
        }
    )
    return EvidenceBundle(kind=kind, facts=facts, payload=payload, statement=statement, evidence=evidence)


def fallback_findings(b: EvidenceBundle) -> list[str]:
    """From the (sanitized) source itself when the model gave nothing usable."""
    src = b.payload["source"]
    if b.kind == "statement":
        out = [f"Сарын дундаж орлого {src['avg_inflow']:,}₮, зарлага {src['avg_outflow']:,}₮."]
        out += [f["label"] for f in src.get("flags", [])]
        return out[:MAX_ITEMS]
    return [f"{i['label']}: {i['value']}" for i in src.get("summary", [])][:MAX_ITEMS]


class EvidenceSpecialist(Specialist[EvidenceFindingsOut]):
    name = "evidence_analyst_graph"
    schema = EvidenceFindingsOut
    system = prompts.EVIDENCE_ANALYST

    async def load(self, state: SpecialistState, services: CaseServices) -> SpecialistState:
        kind: AdviceKind = state["kind"]  # type: ignore[typeddict-item, assignment]
        bundle = await load_bundle(services, kind, state["application_id"])
        return loaded(bundle, bundle.payload)

    def _alert_problems(self, i: int, a: EvidenceAlertDraft, b: EvidenceBundle, allowed: set[float]) -> list[str]:
        out = alert_problems(f"alerts[{i}]", a, allowed)
        unknown = set(a.focus_categories or []) - categories_of(b.statement)
        if unknown:
            out.append(f"alerts[{i}].focus_categories: өгөгдөлд байхгүй ангилал — ангиллын нэрийг яг хуул.")
        return out

    def validate(self, draft: EvidenceFindingsOut, state: SpecialistState) -> list[str]:
        b: EvidenceBundle = state["facts"]
        allowed = state["allowed"]
        problems: list[str] = []
        for i, t in enumerate(draft.findings[:MAX_ITEMS]):
            problems += text_problems(f"findings[{i}]", t, allowed)
        for i, t in enumerate(draft.checks[:MAX_ITEMS]):
            problems += text_problems(f"checks[{i}]", t, allowed)
        for i, a in enumerate(draft.alerts[:MAX_AGENT_ALERTS]):
            problems += self._alert_problems(i, a, b, allowed)
        return problems

    def _alert(self, a: EvidenceAlertDraft, b: EvidenceBundle) -> Alert:
        app_id = b.facts.application_id
        focus: DocFocus | None = None
        if b.statement is not None and (a.focus_direction or a.focus_categories):
            focus = DocFocus(
                label=a.title.strip(),
                doc=b.statement.id,
                direction=a.focus_direction,
                categories=list(a.focus_categories) if a.focus_categories else None,
            )
        return Alert(
            id=agent_alert_id(b.kind, app_id, a.title),
            severity=a.severity,
            title=a.title.strip(),
            detail=a.detail,
            evidence=list(a.evidence),
            source="agent",
            focus=focus,
            applicant_tab=None if b.kind == "statement" else b.kind,
        )

    def finish(self, draft: EvidenceFindingsOut | None, state: SpecialistState) -> EvidenceFindings:
        b: EvidenceBundle = state["facts"]
        allowed = state["allowed"]
        findings: list[str] = []
        checks: list[str] = []
        alerts: dict[str, Alert] = {}
        if draft is not None:
            findings = [t.strip() for t in draft.findings[:MAX_ITEMS] if not text_problems("f", t, allowed)]
            checks = [t.strip() for t in draft.checks[:MAX_ITEMS] if not text_problems("c", t, allowed)]
            for i, a in enumerate(draft.alerts[:MAX_AGENT_ALERTS]):
                if not self._alert_problems(i, a, b, allowed):
                    alert = self._alert(a, b)
                    alerts[alert.id] = alert
        return EvidenceFindings(
            kind=b.kind,
            findings=[t for t in findings if t] or fallback_findings(b),
            checks=[t for t in checks if t],
            alerts=list(alerts.values()),
            evidence=[b.evidence],
        )


EVIDENCE_ANALYST_GRAPH = build_graph(EvidenceSpecialist())


class EvidenceAnalyst(SpecialistAgent, IEvidenceAnalyst):
    """Read-only: the caller raises the returned alerts on the case (ICaseService.raise_alerts)."""

    graph = EVIDENCE_ANALYST_GRAPH
    run_name = "evidence_analyst"

    async def analyze(self, kind: AdviceKind, application_id: int) -> EvidenceFindings:
        result: EvidenceFindings = (await self._run(application_id, kind=kind))["result"]
        return result
