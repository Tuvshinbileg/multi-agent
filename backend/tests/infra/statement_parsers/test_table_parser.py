import pytest

from src.domain.modules.statement.rules import analyse
from src.domain.shared.codes import BANKS
from src.domain.shared.exceptions import ValidationError
from src.infra.adapters.statement_parsers import TableStatementParser, default_parsers, parser_registry
from src.infra.adapters.statement_parsers.banks import GolomtParser, KhanParser
from src.infra.adapters.statement_parsers.table_parser import UNREADABLE, parse_amount, parse_date, wrong_layout
from tests.domain.statement.mock_lines import mock_statement
from tests.infra.statement_parsers.pdfgen import make_pdf

COLS_4 = [30, 100, 380, 470]
COLS_5 = [30, 120, 330, 410, 490]
TITLE = [["Хаан банк — Дансны хуулга"], ["Хугацаа: 2026-05-01 – 2026-10-31"], []]


def _fmt(n: int) -> str:
    return f"{n:,.2f}"


def _single_amount_rows(seed: float) -> list[list[str]]:
    mock = mock_statement(seed)
    return [
        [str(r["date"]), str(r["description"]), _fmt(int(r["amount"])), _fmt(int(r["balance"]))]  # type: ignore[call-overload]
        for r in mock.lines
    ]


def _pages(rows: list[list[str]], header: list[str], per_page: int = 40) -> list[list[list[str]]]:
    chunks = [rows[i : i + per_page] for i in range(0, len(rows), per_page)]
    return [[*TITLE, header, *chunks[0]], *[[header, *c] for c in chunks[1:]]]


@pytest.mark.parametrize("grid", [True, False], ids=["ruled-table", "text-lines"])
def test_parses_the_mock_statement_and_analysis_matches(grid: bool) -> None:
    mock = mock_statement(0.9)
    pdf = make_pdf(
        _pages(_single_amount_rows(0.9), ["Огноо", "Гүйлгээний утга", "Дүн", "Үлдэгдэл"]), columns=COLS_4, grid=grid
    )

    parsed = KhanParser().parse(pdf)

    assert (parsed.bank, parsed.period_from, parsed.period_to) == ("khan", "2026-05-01", "2026-10-31")
    got = [(t.id, t.date, t.description, t.amount, t.balance) for t in parsed.transactions]
    want = [(r["id"], r["date"], r["description"], r["amount"], r["balance"]) for r in mock.lines]
    assert got == want
    expected = analyse(mock.parsed(), statement_id="x", file_name="f.pdf")
    assert analyse(parsed, statement_id="x", file_name="f.pdf") == expected


def test_credit_debit_columns_newest_first_and_no_period_line() -> None:
    header = ["Гүйлгээний огноо", "Тайлбар", "Орлого", "Зарлага", "Үлдэгдэл"]
    rows = [
        ["2026.09.30 14:05", "ATM бэлэн мөнгө", "", "50,000", "1,950,000"],
        ["2026.09.25", "Цалин · ABC ХХК", "2,000,000", "", "2,000,000"],
        ["Нийт", "", "2,000,000", "50,000", ""],  # totals row: not a line
    ]
    pdf = make_pdf([[header, *rows]], columns=COLS_5, grid=True)

    parsed = GolomtParser().parse(pdf)

    assert (parsed.period_from, parsed.period_to) == ("2026-09-25", "2026-09-30")
    assert [(t.id, t.date, t.amount, t.balance) for t in parsed.transactions] == [
        ("t1", "2026-09-25", 2_000_000, 2_000_000),
        ("t2", "2026-09-30", -50_000, 1_950_000),
    ]


def test_english_headers() -> None:
    pdf = make_pdf(
        [[["Date", "Description", "Amount", "Balance"], ["2026-10-01", "Salary ACME LLC", "3,000,000", "3,000,000"]]],
        columns=COLS_4,
        grid=True,
    )
    assert KhanParser().parse(pdf).transactions[0].description == "Salary ACME LLC"


def test_pdf_without_lines_is_a_file_error() -> None:
    pdf = make_pdf([[["Сайн байна уу"], ["Энэ бол хуулга биш."]]], columns=[30])
    with pytest.raises(ValidationError) as e:
        GolomtParser().parse(pdf)
    assert e.value.errors == {
        "file": "Голомт банкны хуулгаас гүйлгээ олдсонгүй. Банкаа зөв сонгосон эсэхээ шалгана уу."
    }


@pytest.mark.parametrize("pdf", [b"%PDF-1.4\n%%EOF\n", b"%PDF-garbage"])
def test_broken_pdf_is_a_file_error(pdf: bytes) -> None:
    with pytest.raises(ValidationError) as e:
        KhanParser().parse(pdf)
    assert set(e.value.errors) == {"file"}
    assert e.value.errors["file"] in (UNREADABLE, wrong_layout("khan"))


@pytest.mark.parametrize(
    ("text", "value"),
    [("1,234,567.50", 1_234_568), ("-120,000.00", -120_000), ("−5", -5), ("(1,000)", -1000), ("", None), ("x", None)],
)
def test_parse_amount(text: str, value: int | None) -> None:
    assert parse_amount(text) == value


def test_parse_date() -> None:
    assert parse_date("2026/05/03 10:00") == "2026-05-03"
    assert parse_date("Нийт") is None


def test_registry_has_a_parser_per_bank() -> None:
    registry = parser_registry()
    assert set(registry) == set(BANKS)
    assert all(isinstance(p, TableStatementParser) and p.bank == b for b, p in registry.items())
    assert len(default_parsers()) == len(BANKS)
    assert set(parser_registry([KhanParser()])) == {"khan"}
