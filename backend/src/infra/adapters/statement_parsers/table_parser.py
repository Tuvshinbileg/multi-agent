"""Generic pdfplumber parser for statements laid out as one table of lines.

Recognised layout (any order of columns, header text in Mongolian or English):
    Огноо | Гүйлгээний утга | Дүн                 | Үлдэгдэл
    Огноо | Гүйлгээний утга | Орлого | Зарлага    | Үлдэгдэл
It reads ruled tables first (pdfplumber.extract_tables) and falls back to text lines
("2026-05-25 Цалин · Монгол Шуудан ХК 2,500,000.00 3,580,000.00") for statements without table rules.
The statement period comes from a "2026-05-01 – 2026-10-31" range in the text, else from the lines' dates.

Bank parsers (banks.py) subclass this and override the class attributes when a bank's real layout differs.
"""

import io
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import ClassVar, Literal

import pdfplumber

from src.domain.modules.statement.entity import ParsedStatement, Transaction
from src.domain.modules.statement.service import IStatementParser
from src.domain.shared.codes import BANKS, Bank
from src.domain.shared.exceptions import ValidationError

log = logging.getLogger("los.statement_parser")

Role = Literal["date", "description", "amount", "credit", "debit", "balance"]

UNREADABLE = "PDF файлыг уншиж чадсангүй. Файл гэмтсэн эсвэл нууц үгтэй байж магадгүй."

_DATE = r"\d{4}[-./]\d{2}[-./]\d{2}"
_NUMBER = r"[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
_TIME = r"(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?"


def wrong_layout(bank: Bank) -> str:
    return f"{BANKS[bank]}ны хуулгаас гүйлгээ олдсонгүй. Банкаа зөв сонгосон эсэхээ шалгана уу."


@dataclass(slots=True)
class _Row:
    date: str
    description: str
    amount: int
    balance: int


def parse_date(text: str) -> str | None:
    m = re.fullmatch(rf"\s*({_DATE}){_TIME}\s*", text or "")
    if not m:
        return None
    y, mo, d = re.split(r"[-./]", m.group(1))
    return f"{y}-{mo}-{d}"


def parse_amount(text: str | None) -> int | None:
    """ "1,234,567.50" → 1234568 (₮, rounded half up); "" → None."""
    if text is None:
        return None
    s = text.strip().replace("−", "-").replace("₮", "").replace("MNT", "").strip()
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "").replace(" ", "")
    if not s:
        return None
    try:
        value = Decimal(s)
    except InvalidOperation:
        return None
    n = int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return -n if negative else n


class TableStatementParser(IStatementParser):
    """Parses one bank's statement PDF into lines. Subclasses set `bank` and, if needed, the header keywords."""

    bank: Bank

    # Header keywords per column role, lowercase substrings. Checked in this order for each header cell.
    HEADERS: ClassVar[Sequence[tuple[Role, tuple[str, ...]]]] = (
        ("balance", ("үлдэгдэл", "balance")),
        ("date", ("огноо", "date")),
        ("credit", ("орлого", "кредит", "credit")),
        ("debit", ("зарлага", "дебит", "debit")),
        ("amount", ("дүн", "amount")),
        ("description", ("утга", "тайлбар", "гүйлгээ", "description", "details")),
    )
    PERIOD_RE: ClassVar[re.Pattern[str]] = re.compile(rf"({_DATE})\s*(?:–|—|-|~|to|хүртэл)\s*({_DATE})")
    LINE_RE: ClassVar[re.Pattern[str]] = re.compile(
        rf"^(?P<date>{_DATE}){_TIME}\s+(?P<desc>.+?)\s+(?P<amount>{_NUMBER})\s+(?P<balance>{_NUMBER})$"
    )

    def parse(self, pdf: bytes) -> ParsedStatement:
        try:
            with pdfplumber.open(io.BytesIO(pdf)) as doc:
                pages = [(page.extract_tables() or [], page.extract_text() or "") for page in doc.pages]
        except Exception as exc:  # pdfminer raises many types for broken / encrypted files
            log.info("statement PDF unreadable (%s): %s", self.bank, type(exc).__name__)
            raise ValidationError({"file": UNREADABLE}) from exc

        text = "\n".join(t for _, t in pages)
        rows = self._table_rows([tbl for tables, _ in pages for tbl in tables]) or self._text_rows(text)
        if not rows:
            raise ValidationError({"file": wrong_layout(self.bank)})
        if rows[0].date > rows[-1].date:  # newest-first statements
            rows.reverse()
        rows.sort(key=lambda r: r.date)  # stable: keeps the bank's order within a day

        period = self.PERIOD_RE.search(text)
        if period and parse_date(period.group(1)) and parse_date(period.group(2)):
            period_from, period_to = parse_date(period.group(1)), parse_date(period.group(2))
        else:
            period_from, period_to = rows[0].date, rows[-1].date
        transactions = [
            Transaction(
                id=f"t{i}", date=r.date, description=r.description, category="", amount=r.amount, balance=r.balance
            )
            for i, r in enumerate(rows, start=1)
        ]
        return ParsedStatement(
            bank=self.bank, period_from=period_from or "", period_to=period_to or "", transactions=transactions
        )

    # --- ruled tables -------------------------------------------------------------------------------------------

    def _roles(self, header: Sequence[str | None]) -> dict[Role, int] | None:
        roles: dict[Role, int] = {}
        for i, cell in enumerate(header):
            text = " ".join((cell or "").lower().split())
            if not text:
                continue
            for role, keywords in self.HEADERS:
                if role not in roles and any(k in text for k in keywords):
                    roles[role] = i
                    break
        has_amount = "amount" in roles or ("credit" in roles and "debit" in roles)
        if {"date", "description", "balance"} <= roles.keys() and has_amount:
            return roles
        return None

    def _table_rows(self, tables: list[list[list[str | None]]]) -> list[_Row]:
        rows: list[_Row] = []
        roles: dict[Role, int] | None = None
        for table in tables:
            for cells in table:
                found = self._roles(cells)
                if found:
                    roles = found  # a header row; tables on later pages may repeat it or not
                    continue
                if roles is None or len(cells) <= max(roles.values()):
                    continue
                row = self._row(cells, roles)
                if row:
                    rows.append(row)
        return rows

    @staticmethod
    def _row(cells: Sequence[str | None], roles: dict[Role, int]) -> _Row | None:
        def cell(role: Role) -> str | None:
            return cells[roles[role]] if role in roles else None

        day = parse_date(cell("date") or "")
        balance = parse_amount(cell("balance"))
        if day is None or balance is None:
            return None
        if "amount" in roles:
            amount = parse_amount(cell("amount"))
        else:
            credit, debit = parse_amount(cell("credit")), parse_amount(cell("debit"))
            amount = None if credit is None and debit is None else (credit or 0) - abs(debit or 0)
        if amount is None:
            return None
        description = " ".join((cell("description") or "").split())
        return _Row(date=day, description=description, amount=amount, balance=balance)

    # --- text lines ---------------------------------------------------------------------------------------------

    def _text_rows(self, text: str) -> list[_Row]:
        rows = []
        for line in text.splitlines():
            m = self.LINE_RE.match(" ".join(line.split()))
            if not m:
                continue
            day, amount, balance = parse_date(m["date"]), parse_amount(m["amount"]), parse_amount(m["balance"])
            if day is None or amount is None or balance is None:
                continue
            rows.append(_Row(date=day, description=m["desc"], amount=amount, balance=balance))
        return rows
