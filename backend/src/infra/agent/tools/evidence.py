"""Read tools over the evidence saved on a case: ЗМС / ХУР pulls and bank statements."""

from typing import Any, Literal

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime

from src.domain.modules.chat.entity import FocusEvent
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.statement.entity import DocFocus, StatementAnalysis
from src.domain.shared.codes import BANKS, INFO_SOURCES, InfoSource
from src.infra.agent.context import AgentContext
from src.infra.agent.tools._common import check_scope, emit, result


def info_json(r: InfoFetchResult) -> dict[str, Any]:
    """A saved pull with its source and time. Protected attributes (age, gender, birth date) are dropped by
    `result()` (sanitize), like every other tool result."""
    return {
        "source": r.source,
        "source_label": INFO_SOURCES[r.source]["label"],
        "fetched_at": r.fetched_at,
        "subject": {"full_name": r.subject.full_name, "register_masked": r.subject.register_masked},
        "summary": [{"label": i.label, "value": i.value, "tone": i.tone} for i in r.summary],
        "sections": [{"title": s.title, "columns": s.columns, "rows": s.rows, "empty": s.empty} for s in r.sections],
        "income": r.income,
    }


def statement_json(s: StatementAnalysis) -> dict[str, Any]:
    """Aggregates only. Individual transactions never go to the model."""
    return {
        "id": s.id,
        "bank": s.bank,
        "bank_label": BANKS.get(s.bank, s.bank),
        "file_name": s.file_name,
        "period_from": s.period_from,
        "period_to": s.period_to,
        "avg_inflow": s.avg_inflow,
        "avg_outflow": s.avg_outflow,
        "avg_balance": s.avg_balance,
        "salary": {"employer": s.salary.employer, "amount": s.salary.amount} if s.salary else None,
        "loan_payments": s.loan_payments,
        "transaction_count": s.transaction_count,
        "monthly": [{"month": m.month, "inflow": m.inflow, "outflow": m.outflow} for m in s.monthly],
        "outflow_by_category": [{"category": c.category, "amount": c.amount} for c in s.outflow_by_category],
        "inflow_by_source": [{"source": c.source, "amount": c.amount} for c in s.inflow_by_source],
        "flags": [{"label": f.label, "tone": f.tone} for f in s.flags],
    }


@tool
async def get_case_info(
    application_id: int, runtime: ToolRuntime[AgentContext], source: InfoSource | None = None
) -> str:
    """ЗМС (zms, credit bureau) / ХУР (khur, state registry) data already pulled for the case, with
    fetched_at. Missing source → not pulled yet: offer InfoFetch instead of guessing."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    case = await ctx.services.cases.applicant(application_id)
    sources: list[InfoSource] = [source] if source else ["zms", "khur"]
    return result(
        {
            "application_id": application_id,
            "info": {s: info_json(case.info[s]) if s in case.info else None for s in sources},
        }
    )


@tool
async def get_case_statements(application_id: int, runtime: ToolRuntime[AgentContext]) -> str:
    """Bank statement analyses saved on the case (newest first): bank, period, average in/outflow and
    balance, salary, other loan payments, monthly flows, category totals, flags."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    statements = await ctx.services.statements.list_for_case(application_id)
    return result(
        {
            "application_id": application_id,
            "count": len(statements),
            "statements": [statement_json(s) for s in statements],
        }
    )


@tool
async def get_statement_transactions(
    application_id: int,
    label: str,
    runtime: ToolRuntime[AgentContext],
    direction: Literal["in", "out"] | None = None,
    categories: list[str] | None = None,
    statement_id: str | None = None,
) -> str:
    """Highlight statement lines in the case's document viewer (direction in/out and/or categories, e.g.
    "Цалин", "Бэлэн мөнгө", "Зээлийн төлөлт", "Мөрийтэй тоглоом"). `label` is the Mongolian caption.
    Returns only the count and total; never list transactions in chat — add a DocRef with the same filter."""
    ctx = runtime.context
    check_scope(ctx, application_id)
    focus = DocFocus(label=label, doc=statement_id, direction=direction, categories=categories or None)
    lines = await ctx.services.statements.transactions(application_id, focus)
    emit(FocusEvent(focus=focus))
    return result(
        {
            "application_id": application_id,
            "focus": {"label": label, "direction": direction, "categories": categories},
            "count": len(lines),
            "total_in": sum(t.amount for t in lines if t.amount > 0),
            "total_out": -sum(t.amount for t in lines if t.amount < 0),
        }
    )
