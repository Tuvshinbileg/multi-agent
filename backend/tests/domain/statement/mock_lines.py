"""Python port of the frontend mock's statement lines (frontend/src/lib/mock/transactions.ts + the parameters
statements/analyze/route.ts derives from its seed), so the rules can be checked against the mock's own data."""

import math
from dataclasses import dataclass

from src.domain.modules.statement.entity import ParsedStatement, Transaction

MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
EMPLOYER = "Монгол Шуудан ХК"


def js_round(x: float) -> int:
    return math.floor(x + 0.5)


def r1000(n: float) -> int:
    return js_round(n / 1000) * 1000


@dataclass
class MockStatement:
    seed: float
    salary_amount: int
    has_salary: bool
    loan_payments: int
    avg_outflow: int
    gambling: bool
    cash_burst: bool
    lines: list[dict[str, object]]  # with the mock's category, for comparison

    def parsed(self) -> ParsedStatement:
        """What a parser would hand over: the same lines, uncategorised."""
        return ParsedStatement(
            bank="khan",
            period_from="2026-05-01",
            period_to="2026-10-31",
            transactions=[
                Transaction(
                    id=str(r["id"]),
                    date=str(r["date"]),
                    description=str(r["description"]),
                    category="",
                    amount=int(r["amount"]),  # type: ignore[call-overload]
                    balance=int(r["balance"]),  # type: ignore[call-overload]
                )
                for r in self.lines
            ],
        )

    def ids(self, category: str, since: str = "") -> list[str]:
        return [str(r["id"]) for r in self.lines if r["category"] == category and str(r["date"]) >= since]


def mock_statement(seed: float) -> MockStatement:
    salary_amount = js_round((1_800_000 + seed * 3_000_000) / 10_000) * 10_000
    has_salary = seed > 0.15
    loan_payments = js_round((seed * 900_000) / 10_000) * 10_000
    monthly = []
    for i, _ in enumerate(MONTHS):
        inflow = r1000(salary_amount * (1.1 + ((i * 7) % 5) / 20))
        outflow = r1000(inflow * (0.78 + seed * 0.25 + ((i * 3) % 4) / 50))
        monthly.append((inflow, outflow))
    avg_outflow = js_round(sum(o for _, o in monthly) / len(monthly))
    gambling, cash_burst = seed > 0.85, seed > 0.3
    salary = salary_amount if has_salary else None

    rows: list[dict[str, object]] = []

    def add(date: str, description: str, category: str, amount: float) -> None:
        rows.append({"date": date, "description": description, "category": category, "amount": r1000(amount)})

    for i, m in enumerate(MONTHS):
        wobble = 1 + (((i * 7) % 5) - 2) / 20
        if salary:
            add(f"{m}-25", f"Цалин · {EMPLOYER}", "Цалин", salary)
        add(f"{m}-12", "Шилжүүлэг хүлээн авсан", "Хүлээн авсан шилжүүлэг", (salary or 1_500_000) * 0.25 * wobble)
        if loan_payments > 0:
            add(f"{m}-05", "Зээлийн төлөлт · Хаан банк", "Зээлийн төлөлт", -loan_payments)
        add(f"{m}-03", "СӨХ, цахилгаан, интернэт", "Төлбөр тооцоо (СӨХ, цахилгаан, утас)", -avg_outflow * 0.11)
        add(f"{m}-08", "Номин супермаркет", "Хоол хүнс, дэлгүүр", -avg_outflow * 0.12 * wobble)
        add(f"{m}-19", "Эмарт", "Хоол хүнс, дэлгүүр", -avg_outflow * 0.15)
        add(f"{m}-14", "ATM бэлэн мөнгө", "Бэлэн мөнгө", -avg_outflow * 0.05)
        add(f"{m}-27", "ATM бэлэн мөнгө", "Бэлэн мөнгө", -avg_outflow * 0.04)
        add(f"{m}-10", "Шатахуун · Магнай трейд", "Шатахуун, тээвэр", -avg_outflow * 0.07)
        add(f"{m}-16", "Шилжүүлэг илгээсэн", "Шилжүүлэг", -avg_outflow * 0.19 * wobble)
        add(f"{m}-21", "Ресторан", "Ресторан, кафе", -avg_outflow * 0.05)
        if gambling and i >= 4:
            add(f"{m}-{'18' if i == 4 else '22'}", "Онлайн бооцоот тоглоом", "Мөрийтэй тоглоом", -avg_outflow * 0.04)
    if cash_burst:
        for i, d in enumerate(["2026-10-29", "2026-10-29", "2026-10-30", "2026-10-31", "2026-10-31"]):
            add(d, "ATM бэлэн мөнгө", "Бэлэн мөнгө", -(300_000 + ((seed * 1000 + i * 137) % 5) * 100_000))

    rows.sort(key=lambda r: str(r["date"]))  # JS sort is stable too
    balance = r1000((salary or 1_500_000) * 0.8)
    for i, r in enumerate(rows, start=1):
        balance += int(r["amount"])  # type: ignore[call-overload]
        r["id"], r["balance"] = f"t{i}", balance
    return MockStatement(seed, salary_amount, has_salary, loan_payments, avg_outflow, gambling, cash_burst, rows)
