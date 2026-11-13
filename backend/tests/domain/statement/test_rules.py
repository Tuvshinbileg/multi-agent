import pytest

from src.domain.modules.statement.entity import ParsedStatement, Transaction
from src.domain.modules.statement.rules import (
    analyse,
    categorise,
    js_round,
    statement_alerts,
)
from tests.domain.statement.mock_lines import EMPLOYER, mock_statement

# 0.9: salary, high loan payments, gambling and a cash burst · 0.5: salary, cash burst · 0.1: no salary, nothing else
SEEDS = [0.9, 0.5, 0.1]


@pytest.mark.parametrize("seed", SEEDS)
def test_categories_match_the_mock(seed: float) -> None:
    mock = mock_statement(seed)
    for line in mock.lines:
        assert categorise(str(line["description"]), int(line["amount"])) == line["category"], line  # type: ignore[call-overload]


@pytest.mark.parametrize(
    ("description", "amount", "category"),
    [
        ("Цалин · Монгол Шуудан ХК", 2_500_000, "Цалин"),
        ("Бэлэн мөнгө тушаасан", 100_000, "Бусад орлого"),
        ("Unitel утасны төлбөр", -30_000, "Төлбөр тооцоо (СӨХ, цахилгаан, утас)"),
        ("Casino Online", -50_000, "Мөрийтэй тоглоом"),
        ("Зээлийн эргэн төлөлт", -400_000, "Зээлийн төлөлт"),
        ("Taxi", -12_000, "Шатахуун, тээвэр"),
        ("Coffee Bean", -8_000, "Ресторан, кафе"),
        ("Тодорхойгүй", -1_000, "Бусад"),
    ],
)
def test_categorise(description: str, amount: int, category: str) -> None:
    assert categorise(description, amount) == category


@pytest.mark.parametrize("seed", SEEDS)
def test_analysis_of_mock_lines(seed: float) -> None:
    mock = mock_statement(seed)
    a = analyse(mock.parsed(), statement_id="s1", file_name="khan.pdf", application_id=1040)

    assert (a.id, a.bank, a.file_name, a.application_id) == ("s1", "khan", "khan.pdf", 1040)
    assert (a.period_from, a.period_to) == ("2026-05-01", "2026-10-31")
    assert a.transaction_count == len(mock.lines)
    assert [t.category for t in a.transactions] == [line["category"] for line in mock.lines]
    assert [m.month for m in a.monthly] == ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    assert sum(m.inflow for m in a.monthly) == sum(int(x["amount"]) for x in mock.lines if int(x["amount"]) > 0)  # type: ignore[call-overload]
    assert a.loan_payments == mock.loan_payments
    if mock.has_salary:
        assert a.salary is not None
        assert (a.salary.employer, a.salary.amount) == (EMPLOYER, mock.salary_amount)
    else:
        assert a.salary is None

    # Weekly (Sunday) end balances across the period, same dates as the mock's chart.
    assert a.balance_trend[0].date == "2026-05-03"
    assert len(a.balance_trend) == 26
    last_before = [int(x["balance"]) for x in mock.lines if str(x["date"]) <= "2026-05-10"][-1]  # type: ignore[call-overload]
    assert a.balance_trend[1].balance == last_before

    cats = [c.category for c in a.outflow_by_category]
    assert "Бусад" not in cats or cats[-1] == "Бусад"
    amounts = [c.amount for c in a.outflow_by_category if c.category != "Бусад"]
    assert amounts == sorted(amounts, reverse=True)
    assert [s.source for s in a.inflow_by_source] == (
        ["Цалин", "Хүлээн авсан шилжүүлэг"] if mock.has_salary else ["Хүлээн авсан шилжүүлэг"]
    )

    # Flags: the mock's texts, tones, order and line ids.
    ratio = a.avg_outflow / a.avg_inflow
    expected = [
        ("Тогтмол цалингийн орлоготой", "success", mock.ids("Цалин"))
        if mock.has_salary
        else ("Тогтмол цалингийн орлого илрээгүй", "warning", None),
        ("Зарлага орлоготой бараг тэнцүү", "danger", None)
        if ratio > 0.95
        else (f"Орлогын {js_round((1 - ratio) * 100)}% хуримтлагддаг", "success", None),
    ]
    if mock.loan_payments > 500_000:
        expected.append(("Бусад байгууллагад өндөр зээлийн төлөлт", "warning", mock.ids("Зээлийн төлөлт")))
    if mock.gambling:
        expected.append(("Мөрийтэй тоглоомын гүйлгээ илэрсэн", "danger", mock.ids("Мөрийтэй тоглоом")))
    if mock.cash_burst:
        burst = mock.ids("Бэлэн мөнгө", since="2026-10-29")
        expected.append((f"Сүүлийн 3 хоногт {len(burst)} удаа бэлэн мөнгө таталт хийсэн", "warning", burst))
    assert [(f.label, f.tone, f.transaction_ids) for f in a.flags] == expected


def test_alerts_match_frontend_statement_alerts() -> None:
    a = analyse(mock_statement(0.9).parsed(), statement_id="abc", file_name="khan.pdf")
    alerts = statement_alerts(a)
    non_success = [(i, f) for i, f in enumerate(a.flags) if f.tone != "success"]
    assert [x.id for x in alerts] == [f"stmt-abc-{i}" for i, _ in non_success]
    for alert, (_, flag) in zip(alerts, non_success, strict=True):
        assert (alert.severity, alert.title, alert.source) == (flag.tone, flag.label, "statement")
        assert alert.evidence == ["Хаан банк · khan.pdf", "Хугацаа: 2026-05-01 – 2026-10-31"]
        if flag.transaction_ids:
            assert alert.focus is not None
            assert (alert.focus.label, alert.focus.doc, alert.focus.ids) == (flag.label, "abc", flag.transaction_ids)
        else:
            assert alert.focus is None


def _tx(i: int, date: str, description: str, amount: int, balance: int) -> Transaction:
    return Transaction(id=f"t{i}", date=date, description=description, category="", amount=amount, balance=balance)


def test_spending_everything_is_danger_and_small_cash_runs_are_not_flagged() -> None:
    parsed = ParsedStatement(
        bank="golomt",
        period_from="2026-09-01",
        period_to="2026-09-30",
        transactions=[
            _tx(1, "2026-09-02", "Шилжүүлэг хүлээн авсан", 1_000_000, 1_000_000),
            _tx(2, "2026-09-10", "Эмарт", -900_000, 100_000),
            _tx(3, "2026-09-29", "ATM бэлэн мөнгө", -50_000, 50_000),
            _tx(4, "2026-09-30", "ATM бэлэн мөнгө", -40_000, 10_000),
        ],
    )
    a = analyse(parsed, statement_id="s", file_name="g.pdf")
    assert [(f.label, f.tone) for f in a.flags] == [
        ("Тогтмол цалингийн орлого илрээгүй", "warning"),
        ("Зарлага орлоготой бараг тэнцүү", "danger"),
    ]
    assert (a.avg_inflow, a.avg_outflow, a.loan_payments) == (1_000_000, 990_000, 0)
    # Daily average: 0 on the 1st, 1,000,000 for the 2nd-9th, 100,000 for the 10th-28th, then 50,000 and 10,000.
    assert a.avg_balance == js_round((0 + 8 * 1_000_000 + 19 * 100_000 + 50_000 + 10_000) / 30)
    assert [p.date for p in a.balance_trend] == ["2026-09-06", "2026-09-13", "2026-09-20", "2026-09-27"]
    assert a.outflow_by_category[0].category == "Хоол хүнс, дэлгүүр"


def test_one_salary_credit_is_not_a_regular_salary() -> None:
    parsed = ParsedStatement(
        bank="khan",
        period_from="2026-08-01",
        period_to="2026-09-30",
        transactions=[_tx(1, "2026-08-25", "Цалин · ABC ХХК", 2_000_000, 2_000_000)],
    )
    a = analyse(parsed, statement_id="s", file_name="k.pdf")
    assert a.salary is None
    assert a.flags[0].label == "Тогтмол цалингийн орлого илрээгүй"
    assert a.inflow_by_source[0].source == "Цалин"
    assert a.inflow_by_source[0].amount == 1_000_000  # monthly average over the two months


def test_no_lines() -> None:
    a = analyse(
        ParsedStatement(bank="xac", period_from="", period_to="", transactions=[]), statement_id="s", file_name="x.pdf"
    )
    assert (a.avg_inflow, a.avg_balance, a.transaction_count, a.balance_trend) == (0, 0, 0, [])
    assert a.flags[1].tone == "danger"


@pytest.mark.parametrize(
    ("description", "employer"),
    [
        ("Цалин · Монгол Шуудан ХК", "Монгол Шуудан ХК"),
        ("Salary - ACME LLC", "ACME LLC"),
        ("ABC ХХК цалин", "ABC ХХК"),
        ("Цалин", "Тодорхойгүй"),
        ("Цалин ·", "Тодорхойгүй"),
    ],
)
def test_employer(description: str, employer: str) -> None:
    parsed = ParsedStatement(
        bank="khan",
        period_from="2026-08-01",
        period_to="2026-09-30",
        transactions=[
            _tx(1, "2026-08-25", description, 2_000_000, 2_000_000),
            _tx(2, "2026-09-25", description, 2_100_000, 4_100_000),
        ],
    )
    salary = analyse(parsed, statement_id="s", file_name="k.pdf").salary
    assert salary is not None
    assert (salary.employer, salary.amount) == (employer, 2_050_000)


@pytest.mark.parametrize(("period_from", "period_to"), [("", ""), ("2026-10-31", "2026-10-01")])
def test_unusable_period_falls_back_to_the_lines(period_from: str, period_to: str) -> None:
    parsed = ParsedStatement(
        bank="khan",
        period_from=period_from,
        period_to=period_to,
        transactions=[
            _tx(1, "2026-09-05", "Шилжүүлэг хүлээн авсан", 1_000_000, 1_000_000),
            _tx(2, "2026-10-29", "ATM", -10_000, 990_000),
            _tx(3, "2026-10-30", "ATM", -10_000, 980_000),
            _tx(4, "2026-10-30", "ATM", -10_000, 970_000),
        ],
    )
    a = analyse(parsed, statement_id="s", file_name="k.pdf")
    assert [m.month for m in a.monthly] == ["2026-09", "2026-10"]
    assert a.avg_balance == js_round((1_000_000 + 990_000 + 980_000 + 970_000) / 4)
    assert a.balance_trend == []
