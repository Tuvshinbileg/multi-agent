from src.api.schemas.base import Schema
from src.domain.shared.codes import Bank, Tone


class TransactionDTO(Schema):
    id: str
    date: str
    description: str
    category: str
    amount: int
    balance: int


class SalaryDTO(Schema):
    employer: str
    amount: int


class MonthlyDTO(Schema):
    month: str
    inflow: int
    outflow: int


class BalancePointDTO(Schema):
    date: str
    balance: int


class CategoryAmountDTO(Schema):
    category: str
    amount: int


class SourceAmountDTO(Schema):
    source: str
    amount: int


class FlagDTO(Schema):
    label: str
    tone: Tone
    transaction_ids: list[str] | None = None


class StatementAnalysisResponse(Schema):
    """POST /api/statements/analyze (multipart: bank, file, application_id?) and GET /api/cases/{id}/statements."""

    id: str
    bank: Bank
    file_name: str
    period_from: str
    period_to: str
    avg_inflow: int
    avg_outflow: int
    avg_balance: int
    salary: SalaryDTO | None
    loan_payments: int
    transaction_count: int
    monthly: list[MonthlyDTO]
    balance_trend: list[BalancePointDTO]
    outflow_by_category: list[CategoryAmountDTO]
    inflow_by_source: list[SourceAmountDTO]
    flags: list[FlagDTO]
    transactions: list[TransactionDTO]
    application_id: int | None = None
