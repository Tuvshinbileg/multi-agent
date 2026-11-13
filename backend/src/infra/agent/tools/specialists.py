"""Specialist agents as Orchestrator tools (agent-as-tool, docs/agent-design.md §1.3, §3).

The specialists only read and return structured results; these tools persist what they found through the case
service (assessment, alerts) and then emit it on the stream, like every other tool. Numbers always come from the
scoring code, never from a model.

calculate_score vs. run_credit_analysis: both score with the same code. calculate_score is the cheap, deterministic
path (no model call: score, factors and the fixed summary). run_credit_analysis is the evaluation: it also reads
the pulled ЗМС/ХУР and statements, lets the Credit Analyst write the summary and grounded risk alerts, may only make
the recommendation more cautious, and runs Policy Guard on it. Its assessment replaces the calculate_score one.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime

from src.domain.modules.agents.entity import Evidence, PolicyCheck
from src.domain.modules.agents.explain import policy_alert
from src.domain.modules.case.entity import Alert, Assessment
from src.domain.modules.chat.entity import AssessmentEvent
from src.domain.shared.codes import DECISIONS, DTI_LIMIT, AdviceKind, Decision
from src.infra.agent.context import AgentContext, AgentSpecialists
from src.infra.agent.tools._common import ToolRefusal, check_scope, emit, persist_alerts, result

log = logging.getLogger("los.agent")

# Tells the model what to do with a non-pass Policy Guard verdict (the officer still decides).
POLICY_NOTE = (
    "Policy Guard found issues: tell the officer each reason in your answer (Mongolian). "
    "It does not block anything; the officer makes the final decision."
)


def specialists(ctx: AgentContext) -> AgentSpecialists:
    if ctx.services.specialists is None:
        raise ToolRefusal("Мэргэжлийн туслах agent тохируулагдаагүй байна.")
    return ctx.services.specialists


def policy_json(check: PolicyCheck) -> dict[str, Any]:
    out: dict[str, Any] = {"status": check.status, "reasons": list(check.reasons)}
    if check.status != "pass":
        out["must_mention"] = POLICY_NOTE
    return out


def evidence_json(e: Evidence) -> dict[str, Any]:
    return {"source": e.source, "ref": e.ref}


def alert_json(a: Alert) -> dict[str, Any]:
    return {"id": a.id, "severity": a.severity, "title": a.title, "detail": a.detail, "evidence": a.evidence}


async def policy_before_decision(ctx: AgentContext, application_id: int, decision: Decision) -> dict[str, Any] | None:
    """Policy Guard on the officer's decision, before it is recorded. Never blocks: a failure of the check itself
    is logged and the decision goes ahead; a warn / fail becomes the `agent-policy-{id}` alert."""
    if ctx.services.specialists is None:
        return None
    try:
        check = await ctx.services.specialists.policy.check(application_id, decision)
    except Exception as e:
        log.warning("policy guard failed before record_decision: %s", type(e).__name__)
        return None
    await persist_alerts(ctx, application_id, policy_alert(application_id, check))
    return policy_json(check)


@tool
async def run_credit_analysis(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Evaluate a case («үнэл», AI дүгнэлт, before a decision): the Credit Analyst reads the application, the
    applicant's history, pulled ЗМС/ХУР and analyzed statements, scores it with the same code as calculate_score,
    writes a short summary, adds grounded risk alerts and runs Policy Guard on its recommendation. Saves the result
    as the case's assessment. Use this (not calculate_score) to evaluate an application; render ScoreCard from its
    score, risk_level, factors and dti. Copy numbers and factors as given. If policy.must_mention is present, tell
    the officer the policy reasons."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    agents = specialists(ctx)
    analysis, policy = await agents.credit.run(application_id)
    detail = await ctx.services.applications.get(application_id)
    sc = ctx.services.scoring.score(detail.application, detail.applicant)
    # analysis.alerts already holds agent-score-{id} (and agent-policy-{id}); raised once, here.
    # Alerts first, so the saved assessment counts them in its basis (like the mock).
    raised = await persist_alerts(ctx, application_id, analysis.alerts)
    saved = await ctx.services.cases.save_assessment(
        Assessment(
            application_id=application_id,
            recommendation=analysis.recommendation,
            score=sc.score,
            risk_level=sc.risk_level,
            dti=sc.dti,
            factors=analysis.factors,
            summary=analysis.summary,
            generated_at=datetime.now(UTC),
        )
    )
    emit(AssessmentEvent(assessment=saved))
    return result(
        {
            "application_id": application_id,
            "score": sc.score,
            "risk_level": sc.risk_level,
            "dti": sc.dti,
            "dti_limit": DTI_LIMIT,
            "factors": analysis.factors,
            "recommendation": analysis.recommendation,
            "recommendation_label": DECISIONS[analysis.recommendation],
            "score_recommendation": sc.recommendation,
            "summary": saved.summary,
            "evidence": [evidence_json(e) for e in analysis.evidence],
            "alerts": [alert_json(a) for a in analysis.alerts],
            "new_alerts": [a.id for a in raised],
            "policy": policy_json(policy),
        }
    )


@tool
async def run_evidence_analysis(kind: AdviceKind, application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Interpret one evidence source of a case: kind "zms" (credit bureau), "khur" (state registry) or "statement"
    (the latest analyzed bank statement). Returns findings, what the officer should check and risk alerts (raised on
    the case), each with its source. Works only on data already pulled / analyzed for the case."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    findings = await specialists(ctx).evidence.analyze(kind, application_id)
    raised = await persist_alerts(ctx, application_id, findings.alerts)
    return result(
        {
            "application_id": application_id,
            "kind": findings.kind,
            "findings": findings.findings,
            "checks": findings.checks,
            "alerts": [alert_json(a) for a in findings.alerts],
            "new_alerts": [a.id for a in raised],
            "evidence": [evidence_json(e) for e in findings.evidence],
        }
    )


@tool
async def draft_clarification(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Draft questions for the borrower and a request message (for «Нэмэлт мэдээлэл хүсэх» / request_info) from
    the case's open discrepancies and risks. A draft for the officer to edit; nothing is sent or saved."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    draft = await specialists(ctx).clarification.draft(application_id)
    return result(
        {
            "application_id": application_id,
            "questions": draft.questions,
            "message_draft": draft.message_draft,
            "note": "Draft only: the officer edits and sends it.",
        }
    )
