from dataclasses import dataclass, field
from typing import Literal

from src.domain.shared.codes import Bank, Tone


@dataclass(kw_only=True, slots=True)
class DocFocus:
    """Statement lines to highlight, as filters (the agent never sees the lines themselves)."""

    label: str
    doc: str | None = None
    ids: list[str] | None = None
    direction: Literal["in", "out"] | None = None
    categories: list[str] | None = None


@dataclass(kw_only=True, slots=True)
class Transaction:
    """One parsed line. For the document viewer only; never sent to the LLM."""

    id: str
    date: str
    description: str
    category: str
    amount: int  # signed: credit > 0, debit < 0
    balance: int

    def matches(self, f: DocFocus) -> bool:
        if f.ids and self.id not in f.ids:
            return False
        if f.direction == "in" and self.amount <= 0:
            return False
        if f.direction == "out" and self.amount >= 0:
            return False
        return not (f.categories and self.category not in f.categories)


@dataclass(kw_only=True, slots=True)
class Salary:
    employer: str
    amount: int


@dataclass(kw_only=True, slots=True)
class StatementFlag:
    label: str
    tone: Tone
    transaction_ids: list[str] | None = None


@dataclass(kw_only=True, slots=True)
class MonthlyFlow:
    month: str
    inflow: int
    outflow: int


@dataclass(kw_only=True, slots=True)
class BalancePoint:
    date: str
    balance: int


@dataclass(kw_only=True, slots=True)
class CategoryAmount:
    category: str
    amount: int


@dataclass(kw_only=True, slots=True)
class SourceAmount:
    source: str
    amount: int


@dataclass(kw_only=True, slots=True)
class StatementAnalysis:
    id: str
    bank: Bank
    file_name: str
    period_from: str
    period_to: str
    avg_inflow: int
    avg_outflow: int
    avg_balance: int
    salary: Salary | None
    loan_payments: int
    transaction_count: int
    monthly: list[MonthlyFlow] = field(default_factory=list)
    balance_trend: list[BalancePoint] = field(default_factory=list)
    outflow_by_category: list[CategoryAmount] = field(default_factory=list)
    inflow_by_source: list[SourceAmount] = field(default_factory=list)
    flags: list[StatementFlag] = field(default_factory=list)
    transactions: list[Transaction] = field(default_factory=list)
    application_id: int | None = None


@dataclass(kw_only=True, slots=True)
class ParsedStatement:
    """What a bank parser extracts from the PDF, before categorisation and aggregation."""

    bank: Bank
    period_from: str
    period_to: str
    transactions: list[Transaction]
