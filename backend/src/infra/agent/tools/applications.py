"""Read tools over applications, the applicant's history and the portfolio."""

from datetime import date
from typing import Any

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationFilter, ApplicationSummary
from src.domain.modules.case.entity import CaseProgress
from src.domain.modules.chat.entity import ProgressEvent as ProgressChatEvent
from src.domain.shared.codes import LoanType, Status
from src.domain.shared.exceptions import NotFoundError
from src.infra.agent.context import AgentContext
from src.infra.agent.tools._common import check_scope, emit, result


def application_json(a: Application) -> dict[str, Any]:
    return {
        "id": a.id,
        "loan_type": a.loan_type,
        "amount": a.amount,
        "term_months": a.term_months,
        "status": a.status,
        "submitted_at": a.submitted_at,
        "employment_type": a.employment_type,
        "monthly_income": a.monthly_income,
        "monthly_payment": a.monthly_payment,
    }


def applicant_json(p: Applicant) -> dict[str, Any]:
    """Masked register and phone only."""
    return {
        "full_name": p.full_name,
        "register_masked": p.register_masked,
        "phone_masked": p.phone_masked,
        "employment_type": p.employment_type,
        "monthly_income": p.monthly_income,
        "customer_since": p.customer_since,
        "active_loans": p.active_loans,
        "overdue_loans": p.overdue_loans,
    }


def summary_json(s: ApplicationSummary) -> dict[str, Any]:
    return {
        "id": s.id,
        "applicant": s.applicant_name,
        "loan_type": s.loan_type,
        "amount": s.amount,
        "term_months": s.term_months,
        "status": s.status,
        "submitted_at": s.submitted_at,
    }


def progress_json(p: CaseProgress) -> dict[str, Any]:
    return {
        "current_step": p.current_step,
        "step_state": p.state,
        "events": [{"step": e.step, "date": e.date, "note": e.note} for e in p.events],
    }


@tool
async def search_applications(
    runtime: ToolRuntime[AgentContext],
    status: list[Status] | None = None,
    loan_type: list[LoanType] | None = None,
    submitted_from: date | None = None,
    submitted_to: date | None = None,
    query: str | None = None,
    limit: int = 50,
) -> str:
    """List loan applications. Filters: status codes, loan type codes, submission date range (YYYY-MM-DD),
    query = applicant name or "#id". Returns rows (id, applicant, loan_type, amount, term_months, status,
    submitted_at), newest first."""
    rows = await runtime.context.services.applications.search(
        ApplicationFilter(
            status=status,
            loan_type=loan_type,
            submitted_from=submitted_from,
            submitted_to=submitted_to,
            query=query,
            limit=max(1, min(limit, 200)),
        )
    )
    return result({"count": len(rows), "rows": [summary_json(r) for r in rows]})


@tool
async def get_application(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """One loan application with its applicant (register masked) and its review progress
    (current_step, step_state, events). Use it for "where is application #ID" questions too."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    detail = await ctx.services.applications.get(application_id)
    progress: CaseProgress | None
    try:
        progress = await ctx.services.cases.progress(application_id)
    except NotFoundError:
        progress = None
    if progress is not None:
        emit(ProgressChatEvent(progress=progress))
    return result(
        {
            "application": application_json(detail.application),
            "applicant": applicant_json(detail.applicant),
            "progress": progress_json(progress) if progress else None,
        }
    )


@tool
async def get_applicant_history(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """The applicant's other loan applications (newest first) for the given application."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    case = await ctx.services.cases.applicant(application_id)
    history = [summary_json(h) for h in case.history if h.id != application_id]
    return result({"application_id": application_id, "count": len(history), "applications": history})


@tool
async def get_portfolio_stats(runtime: ToolRuntime[AgentContext], months: int = 6) -> str:
    """Portfolio by month: disbursed amount (million MNT), number of loans, NPL percent."""
    stats = await runtime.context.services.portfolio.stats(max(1, min(months, 24)))
    return result(
        {
            "months": stats.months,
            "disbursed_mln": stats.disbursed_mln,
            "counts": stats.counts,
            "npl_pct": stats.npl_pct,
        }
    )
