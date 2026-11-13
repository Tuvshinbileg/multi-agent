"""One parser per bank (IStatementParser.bank). All use the generic table layout for now.

TODO(A3): no real statement PDFs yet (backend-plan §10 q.2). When a bank's sample arrives, override HEADERS /
LINE_RE / PERIOD_RE here (or parse() for layouts that aren't one table) and add a fixture-based test.
"""

from src.infra.adapters.statement_parsers.table_parser import TableStatementParser


class KhanParser(TableStatementParser):
    """Хаан банк. TODO: real layout (eBanking export: separate Орлого/Зарлага columns expected)."""

    bank = "khan"


class GolomtParser(TableStatementParser):
    """Голомт банк. TODO: real layout."""

    bank = "golomt"


class TdbParser(TableStatementParser):
    """Худалдаа хөгжлийн банк. TODO: real layout (may be English headers: Date / Description / Debit / Credit)."""

    bank = "tdb"


class StateBankParser(TableStatementParser):
    """Төрийн банк. TODO: real layout."""

    bank = "state"


class XacParser(TableStatementParser):
    """Хас банк. TODO: real layout."""

    bank = "xac"


class CapitronParser(TableStatementParser):
    """Капитрон банк. TODO: real layout."""

    bank = "capitron"


class BogdParser(TableStatementParser):
    """Богд банк. TODO: real layout."""

    bank = "bogd"
