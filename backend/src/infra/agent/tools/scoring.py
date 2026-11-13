"""Score, DTI, assessment and the human decision. Numbers come from code; the model only explains them."""

from datetime import UTC, datetime
from typing import Any

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime

from src.domain.modules.agents.explain import score_alert, score_summary
from src.domain.modules.case.entity import Assessment
from src.domain.modules.chat.entity import AssessmentEvent, ProgressEvent
from src.domain.shared.codes import DECISIONS, DTI_LIMIT, Decision
from src.domain.shared.exceptions import NotFoundError
from src.infra.agent.context import AgentContext
from src.infra.agent.tools._common import ToolRefusal, check_scope, emit, persist_alerts, result
from src.infra.agent.tools.applications import progress_json
from src.infra.agent.tools.specialists import policy_before_decision


def assessment_json(a: Assessment) -> dict[str, Any]:
    return {
        "application_id": a.application_id,
        "recommendation": a.recommendation,
        "score": a.score,
        "risk_level": a.risk_level,
        "dti": a.dti,
        "factors": a.factors,
        "summary": a.summary,
        "generated_at": a.generated_at,
        "basis": {"statement_ids": a.statement_ids, "alert_ids": a.alert_ids, "info_fetched": a.info_fetched},
        "decision": a.decision,
    }


@tool
async def calculate_score(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Quick deterministic credit score of an application (no analyst): score (0–1000), risk_level, DTI %,
    factors and the scoring model's recommendation. Saves the result as the case's assessment. For evaluating a
    case use run_credit_analysis instead (same score, plus the evidence, analyst summary and policy check); use
    this for a quick re-score or "what is the score" questions. Copy the numbers and factors as given; never
    change or add to them."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    detail = await ctx.services.applications.get(application_id)
    sc = ctx.services.scoring.score(detail.application, detail.applicant)
    # Alerts first, so the saved assessment counts its own alert in its basis (like the mock).
    saved_alerts = await persist_alerts(ctx, application_id, score_alert(application_id, sc))
    saved = await ctx.services.cases.save_assessment(
        Assessment(
            application_id=application_id,
            recommendation=sc.recommendation,
            score=sc.score,
            risk_level=sc.risk_level,
            dti=sc.dti,
            factors=sc.factors,
            summary=score_summary(sc),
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
            "factors": sc.factors,
            "recommendation": sc.recommendation,
            "summary": saved.summary,
            "alerts": [a.title for a in saved_alerts],
        }
    )


@tool
async def calculate_dti(application_id: int, runtime: ToolRuntime[AgentContext], income: int | None = None) -> str:
    """Debt-to-income (%) of the requested loan's monthly payment against the declared income, or against
    `income` (e.g. the income confirmed by a statement or ХУР)."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    app = (await ctx.services.applications.get(application_id)).application
    base = income if income and income > 0 else app.monthly_income
    dti = app.dti(base)
    return result(
        {
            "application_id": application_id,
            "monthly_payment": app.monthly_payment,
            "income": base,
            "income_basis": "given" if base != app.monthly_income else "declared",
            "dti": dti,
            "dti_limit": DTI_LIMIT,
            "over_limit": dti > DTI_LIMIT,
        }
    )


@tool
async def get_assessment(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """The case's latest assessment (score, factors, recommendation, summary, what it was based on, and the
    officer's decision if recorded)."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    try:
        a = await ctx.services.cases.assessment(application_id)
    except NotFoundError:
        return result({"application_id": application_id, "assessment": None, "note": "Кейсийг үнэлээгүй байна."})
    return result({"application_id": application_id, "assessment": assessment_json(a)})


@tool
async def record_decision(
    application_id: int,
    decision: Decision,
    runtime: ToolRuntime[AgentContext],
    comment: str | None = None,
) -> str:
    """Record the officer's decision. Only when the user message carries the DecisionPanel context
    {action: "record_decision", ...}; pass exactly those values. Policy Guard checks the decision first but never
    blocks it: if the result's policy.must_mention is present, tell the officer the policy reasons."""
    ctx = runtime.context
    confirmed = ctx.decision
    if confirmed is None:
        raise ToolRefusal("Шийдвэрийг зөвхөн ажилтан DecisionPanel-ээр баталгаажуулж бүртгэнэ.")
    if confirmed.application_id != application_id or confirmed.decision != decision:
        raise ToolRefusal(
            f"Баталгаажсан шийдвэр: #{confirmed.application_id} {confirmed.decision}. Өөр утгаар бүртгэхгүй."
        )
    check_scope(ctx, application_id)
    policy = await policy_before_decision(ctx, application_id, confirmed.decision)
    # The officer's own comment is authoritative, not the model's paraphrase.
    outcome = await ctx.services.cases.record_decision(application_id, confirmed.decision, confirmed.comment)
    if outcome.assessment is not None:
        emit(AssessmentEvent(assessment=outcome.assessment))
    emit(ProgressEvent(progress=outcome.progress))
    payload: dict[str, Any] = {
        "application_id": application_id,
        "decision": confirmed.decision,
        "decision_label": DECISIONS[confirmed.decision],
        "comment": confirmed.comment,
        "recorded_at": datetime.now(UTC),
        "progress": progress_json(outcome.progress),
    }
    if policy is not None:
        payload["policy"] = policy
    return result(payload)
