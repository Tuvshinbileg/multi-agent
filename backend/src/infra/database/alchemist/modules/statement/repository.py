from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.domain.modules.statement.entity import (
    BalancePoint,
    CategoryAmount,
    MonthlyFlow,
    Salary,
    SourceAmount,
    StatementAnalysis,
    StatementFlag,
    Transaction,
)
from src.domain.modules.statement.repository import IStatementRepository
from src.domain.shared.codes import Bank, Tone
from src.infra.database.alchemist.models import StatementModel, StatementTransactionModel


def _aggregates(a: StatementAnalysis) -> dict[str, Any]:
    return {
        "avg_inflow": a.avg_inflow,
        "avg_outflow": a.avg_outflow,
        "avg_balance": a.avg_balance,
        "salary": asdict(a.salary) if a.salary else None,
        "loan_payments": a.loan_payments,
        "transaction_count": a.transaction_count,
        "monthly": [asdict(x) for x in a.monthly],
        "balance_trend": [asdict(x) for x in a.balance_trend],
        "outflow_by_category": [asdict(x) for x in a.outflow_by_category],
        "inflow_by_source": [asdict(x) for x in a.inflow_by_source],
        "flags": [asdict(x) for x in a.flags],
    }


def _to_analysis(m: StatementModel) -> StatementAnalysis:
    g = m.aggregates
    return StatementAnalysis(
        id=m.id,
        bank=cast(Bank, m.bank),
        file_name=m.file_name,
        period_from=m.period_from,
        period_to=m.period_to,
        avg_inflow=g["avg_inflow"],
        avg_outflow=g["avg_outflow"],
        avg_balance=g["avg_balance"],
        salary=Salary(**g["salary"]) if g.get("salary") else None,
        loan_payments=g["loan_payments"],
        transaction_count=g["transaction_count"],
        monthly=[MonthlyFlow(**x) for x in g.get("monthly", [])],
        balance_trend=[BalancePoint(**x) for x in g.get("balance_trend", [])],
        outflow_by_category=[CategoryAmount(**x) for x in g.get("outflow_by_category", [])],
        inflow_by_source=[SourceAmount(**x) for x in g.get("inflow_by_source", [])],
        flags=[
            StatementFlag(label=x["label"], tone=cast(Tone, x["tone"]), transaction_ids=x.get("transaction_ids"))
            for x in g.get("flags", [])
        ],
        transactions=[
            Transaction(
                id=t.id, date=t.date, description=t.description, category=t.category, amount=t.amount, balance=t.balance
            )
            for t in m.transactions
        ],
        application_id=m.application_id,
    )


class StatementRepository(IStatementRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def save(self, analysis: StatementAnalysis) -> StatementAnalysis:
        """Insert, or replace a statement with the same id (it moves to the top of the case's list)."""
        m = await self._session.get(StatementModel, analysis.id)
        if m is None:
            m = StatementModel(id=analysis.id)
            self._session.add(m)
        m.application_id = analysis.application_id
        m.bank = analysis.bank
        m.file_name = analysis.file_name
        m.period_from = analysis.period_from
        m.period_to = analysis.period_to
        m.aggregates = _aggregates(analysis)
        m.created_at = datetime.now(UTC)  # explicit: orders "newest first" below second resolution
        await self._session.flush()
        await self._session.execute(
            delete(StatementTransactionModel).where(StatementTransactionModel.statement_id == analysis.id)
        )
        self._session.add_all(
            StatementTransactionModel(
                statement_id=analysis.id,
                id=t.id,
                position=i,
                date=t.date,
                description=t.description,
                category=t.category,
                amount=t.amount,
                balance=t.balance,
            )
            for i, t in enumerate(analysis.transactions)
        )
        await self._session.flush()
        return analysis

    def _query(self) -> Any:
        return (
            select(StatementModel)
            .options(selectinload(StatementModel.transactions))
            .execution_options(populate_existing=True)
        )

    async def get(self, statement_id: str) -> StatementAnalysis | None:
        m = await self._session.scalar(self._query().where(StatementModel.id == statement_id))
        return _to_analysis(m) if m else None

    async def list_for_case(self, application_id: int) -> list[StatementAnalysis]:
        rows = await self._session.scalars(
            self._query()
            .where(StatementModel.application_id == application_id)
            .order_by(StatementModel.created_at.desc(), StatementModel.id)
        )
        return [_to_analysis(m) for m in rows.all()]
