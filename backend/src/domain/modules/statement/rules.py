"""Statement rules: categorise parsed lines, aggregate them, raise flags, turn flags into case alerts.

Pure functions (no I/O). Category names, flag texts and thresholds mirror the frontend mock
(`frontend/src/app/api/mock/statements/analyze/route.ts`, `lib/mock/transactions.ts`, `statementAlerts` in
`lib/los/domain.ts`), so the UI and the agent see the same wording from the mock and from the backend.
"""

import math
import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, timedelta
from typing import Final

from src.domain.modules.case.entity import Alert
from src.domain.modules.statement.entity import (
    BalancePoint,
    CategoryAmount,
    DocFocus,
    MonthlyFlow,
    ParsedStatement,
    Salary,
    SourceAmount,
    StatementAnalysis,
    StatementFlag,
    Transaction,
)
from src.domain.shared.codes import BANKS, AlertSeverity

# Inflow sources
SALARY: Final = "Цалин"
TRANSFER_IN: Final = "Хүлээн авсан шилжүүлэг"
OTHER_IN: Final = "Бусад орлого"
INFLOW_SOURCES: Final = (SALARY, TRANSFER_IN, OTHER_IN)

# Outflow categories
LOAN: Final = "Зээлийн төлөлт"
GAMBLING: Final = "Мөрийтэй тоглоом"
CASH: Final = "Бэлэн мөнгө"
BILLS: Final = "Төлбөр тооцоо (СӨХ, цахилгаан, утас)"
GROCERIES: Final = "Хоол хүнс, дэлгүүр"
FUEL: Final = "Шатахуун, тээвэр"
RESTAURANTS: Final = "Ресторан, кафе"
TRANSFER_OUT: Final = "Шилжүүлэг"
OTHER_OUT: Final = "Бусад"

# First match wins, so the more specific rules come first ("Зээлийн төлөлт · Хаан банк" is a loan, not a bank fee).
# Keywords are lowercase substrings of the line description.
INFLOW_RULES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    (SALARY, ("цалин", "salary", "payroll")),
    (TRANSFER_IN, ("шилжүүлэг", "transfer", "орлого хийсэн")),
)
OUTFLOW_RULES: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    (GAMBLING, ("бооцоо", "мөрий", "казино", "casino", "betting", "покер", "poker")),
    (LOAN, ("зээл", "loan", "лизинг", "leasing")),
    (CASH, ("atm", "бэлэн мөнгө", "бэлнээр", "cash")),
    (
        BILLS,
        (
            "сөх",
            "цахилгаан",
            "интернэт",
            "internet",
            "утас",
            "unitel",
            "mobicom",
            "skytel",
            "g-mobile",
            "univision",
            "дулаан",
            "төлбөр тооцоо",
        ),
    ),
    (
        GROCERIES,
        (
            "супермаркет",
            "дэлгүүр",
            "номин",
            "эмарт",
            "e-mart",
            "emart",
            "сансар",
            "cu ",
            "gs25",
            "market",
            "маркет",
            "хүнс",
        ),
    ),
    (FUEL, ("шатахуун", "магнай", "петровис", "шунхлай", "сод монгол", "такси", "taxi", "тээвэр", "автобус", "fuel")),
    (RESTAURANTS, ("ресторан", "кафе", "cafe", "coffee", "кофе", "restaurant", "pub", "паб")),
    (TRANSFER_OUT, ("шилжүүлэг", "transfer")),
)

SALARY_MIN_MONTHS: Final = 2  # salary credits in at least this many months count as a regular salary
EXPENSE_RATIO_DANGER: Final = 0.95  # outflow above 95% of inflow: almost nothing is saved
HIGH_LOAN_PAYMENTS: Final = 500_000  # monthly repayments to other lenders worth a warning
CASH_BURST_DAYS: Final = 3
CASH_BURST_MIN: Final = 3  # this many cash withdrawals in the statement's last 3 days is a warning
UNKNOWN_EMPLOYER: Final = "Тодорхойгүй"


def js_round(x: float) -> int:
    """JavaScript Math.round (halves go up), so numbers match the frontend mock."""
    return math.floor(x + 0.5)


def categorise(description: str, amount: int) -> str:
    text = f" {description.lower()} "
    rules = INFLOW_RULES if amount > 0 else OUTFLOW_RULES
    for category, keywords in rules:
        if any(k in text for k in keywords):
            return category
    return OTHER_IN if amount > 0 else OTHER_OUT


def categorise_all(transactions: Iterable[Transaction]) -> list[Transaction]:
    return [replace(t, category=categorise(t.description, t.amount)) for t in transactions]


def _months(period_from: str, period_to: str, transactions: list[Transaction]) -> list[str]:
    """Calendar months of the period ("2026-05" …); the lines' own months if the period is unusable."""
    try:
        start, end = date.fromisoformat(period_from), date.fromisoformat(period_to)
    except ValueError:
        return sorted({t.date[:7] for t in transactions})
    if end < start:
        return sorted({t.date[:7] for t in transactions})
    months, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def _employer(description: str) -> str:
    """ "Цалин · Монгол Шуудан ХК" → "Монгол Шуудан ХК"."""
    for sep in ("·", "|", " - ", " – ", ":"):
        if sep in description:
            tail = description.split(sep, 1)[1].strip()
            if tail:
                return tail
    stripped = re.sub(r"(?i)\b(цалин(гийн)?|salary|payroll)\b", "", description).strip(" ,.-·")
    return stripped or UNKNOWN_EMPLOYER


def _salary(transactions: list[Transaction], n_months: int) -> Salary | None:
    lines = [t for t in transactions if t.category == SALARY and t.amount > 0]
    per_month: dict[str, int] = defaultdict(int)
    for t in lines:
        per_month[t.date[:7]] += t.amount
    if not per_month or len(per_month) < min(SALARY_MIN_MONTHS, max(1, n_months)):
        return None
    employer = Counter(_employer(t.description) for t in lines).most_common(1)[0][0]
    return Salary(employer=employer, amount=js_round(statistics.median(per_month.values())))


def _opening_balance(transactions: list[Transaction]) -> int:
    first = transactions[0]
    return first.balance - first.amount


def _end_of_day_balances(transactions: list[Transaction]) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in transactions:  # in statement order, so the day's last line wins
        out[t.date] = t.balance
    return out


def _daily_balances(period_from: str, period_to: str, transactions: list[Transaction]) -> list[tuple[date, int]]:
    if not transactions:
        return []
    try:
        start, end = date.fromisoformat(period_from), date.fromisoformat(period_to)
    except ValueError:
        return []
    eod = _end_of_day_balances(transactions)
    dates = sorted(eod)
    balance, i, out = _opening_balance(transactions), 0, []
    day = start
    while day <= end:
        key = day.isoformat()
        while i < len(dates) and dates[i] <= key:
            balance = eod[dates[i]]
            i += 1
        out.append((day, balance))
        day += timedelta(days=1)
    return out


def _monthly_average(amounts: dict[str, int], n_months: int) -> dict[str, int]:
    return {k: js_round(v / n_months) for k, v in amounts.items()}


def _ids(transactions: list[Transaction], category: str) -> list[str]:
    return [t.id for t in transactions if t.category == category]


def statement_flags(
    *,
    transactions: list[Transaction],
    period_to: str,
    salary: Salary | None,
    avg_inflow: int,
    avg_outflow: int,
    loan_payments: int,
) -> list[StatementFlag]:
    flags = [
        StatementFlag(label="Тогтмол цалингийн орлоготой", tone="success", transaction_ids=_ids(transactions, SALARY))
        if salary
        else StatementFlag(label="Тогтмол цалингийн орлого илрээгүй", tone="warning")
    ]
    ratio = avg_outflow / avg_inflow if avg_inflow > 0 else math.inf
    if ratio > EXPENSE_RATIO_DANGER:
        flags.append(StatementFlag(label="Зарлага орлоготой бараг тэнцүү", tone="danger"))
    else:
        flags.append(StatementFlag(label=f"Орлогын {js_round((1 - ratio) * 100)}% хуримтлагддаг", tone="success"))
    if loan_payments > HIGH_LOAN_PAYMENTS:
        flags.append(
            StatementFlag(
                label="Бусад байгууллагад өндөр зээлийн төлөлт",
                tone="warning",
                transaction_ids=_ids(transactions, LOAN),
            )
        )
    gambling = _ids(transactions, GAMBLING)
    if gambling:
        flags.append(StatementFlag(label="Мөрийтэй тоглоомын гүйлгээ илэрсэн", tone="danger", transaction_ids=gambling))
    try:
        since = (date.fromisoformat(period_to) - timedelta(days=CASH_BURST_DAYS - 1)).isoformat()
    except ValueError:
        since = max((t.date for t in transactions), default="")
    burst = [t.id for t in transactions if t.category == CASH and t.amount < 0 and since <= t.date <= period_to]
    if len(burst) >= CASH_BURST_MIN:
        flags.append(
            StatementFlag(
                label=f"Сүүлийн {CASH_BURST_DAYS} хоногт {len(burst)} удаа бэлэн мөнгө таталт хийсэн",
                tone="warning",
                transaction_ids=burst,
            )
        )
    return flags


def analyse(
    parsed: ParsedStatement, *, statement_id: str, file_name: str, application_id: int | None = None
) -> StatementAnalysis:
    """Parsed lines → the StatementAnalysis the UI shows. Amounts are monthly averages over the period's months."""
    txs = categorise_all(parsed.transactions)
    months = _months(parsed.period_from, parsed.period_to, txs) or ["-"]
    n = len(months)

    inflow: dict[str, int] = dict.fromkeys(months, 0)
    outflow: dict[str, int] = dict.fromkeys(months, 0)
    by_category: dict[str, int] = defaultdict(int)
    by_source: dict[str, int] = defaultdict(int)
    for t in txs:
        m = t.date[:7]
        if t.amount > 0:
            inflow[m] = inflow.get(m, 0) + t.amount
            by_source[t.category] += t.amount
        elif t.amount < 0:
            outflow[m] = outflow.get(m, 0) - t.amount
            by_category[t.category] -= t.amount
    monthly = [MonthlyFlow(month=m, inflow=inflow[m], outflow=outflow[m]) for m in months]
    avg_inflow = js_round(sum(inflow.values()) / n)
    avg_outflow = js_round(sum(outflow.values()) / n)

    daily = _daily_balances(parsed.period_from, parsed.period_to, txs)
    if daily:
        avg_balance = js_round(sum(b for _, b in daily) / len(daily))
        balance_trend = [BalancePoint(date=d.isoformat(), balance=b) for d, b in daily if d.weekday() == 6]
    else:
        avg_balance = js_round(sum(t.balance for t in txs) / len(txs)) if txs else 0
        balance_trend = []

    cat_avg = _monthly_average(by_category, n)
    outflow_by_category = sorted(
        (CategoryAmount(category=c, amount=a) for c, a in cat_avg.items() if a > 0),
        key=lambda c: (c.category == OTHER_OUT, -c.amount),  # largest first, the "Бусад" catch-all last
    )
    src_avg = _monthly_average(by_source, n)
    inflow_by_source = [SourceAmount(source=s, amount=src_avg[s]) for s in INFLOW_SOURCES if src_avg.get(s, 0) > 0]

    salary = _salary(txs, n)
    loan_payments = cat_avg.get(LOAN, 0)
    flags = statement_flags(
        transactions=txs,
        period_to=parsed.period_to,
        salary=salary,
        avg_inflow=avg_inflow,
        avg_outflow=avg_outflow,
        loan_payments=loan_payments,
    )
    return StatementAnalysis(
        id=statement_id,
        bank=parsed.bank,
        file_name=file_name,
        period_from=parsed.period_from,
        period_to=parsed.period_to,
        avg_inflow=avg_inflow,
        avg_outflow=avg_outflow,
        avg_balance=avg_balance,
        salary=salary,
        loan_payments=loan_payments,
        transaction_count=len(txs),
        monthly=monthly,
        balance_trend=balance_trend,
        outflow_by_category=outflow_by_category,
        inflow_by_source=inflow_by_source,
        flags=flags,
        transactions=txs,
        application_id=application_id,
    )


def statement_alerts(analysis: StatementAnalysis) -> list[Alert]:
    """Warning/danger flags as case alerts pointing at their lines (ids match the frontend's statementAlerts)."""
    alerts = []
    for i, f in enumerate(analysis.flags):
        if f.tone == "success":
            continue
        severity: AlertSeverity = "danger" if f.tone == "danger" else "warning"
        alerts.append(
            Alert(
                id=f"stmt-{analysis.id}-{i}",
                severity=severity,
                title=f.label,
                source="statement",
                evidence=[
                    f"{BANKS[analysis.bank]} · {analysis.file_name}",
                    f"Хугацаа: {analysis.period_from} – {analysis.period_to}",
                ],
                focus=DocFocus(label=f.label, doc=analysis.id, ids=list(f.transaction_ids))
                if f.transaction_ids
                else None,
            )
        )
    return alerts
