from collections.abc import Iterable, Mapping

from src.domain.modules.statement.service import IStatementParser
from src.domain.shared.codes import BANKS, Bank
from src.infra.adapters.statement_parsers.banks import (
    BogdParser,
    CapitronParser,
    GolomtParser,
    KhanParser,
    StateBankParser,
    TdbParser,
    XacParser,
)


def parser_registry(parsers: Iterable[IStatementParser] | None = None) -> Mapping[Bank, IStatementParser]:
    """Bank code → its parser. Every bank in BANKS must have one (checked here, so a new bank fails at startup)."""
    items = list(parsers) if parsers is not None else default_parsers()
    registry = {p.bank: p for p in items}
    missing = set(BANKS) - registry.keys()
    if parsers is None and missing:
        raise RuntimeError(f"no statement parser for: {', '.join(sorted(missing))}")
    return registry


def default_parsers() -> list[IStatementParser]:
    return [KhanParser(), GolomtParser(), TdbParser(), StateBankParser(), XacParser(), CapitronParser(), BogdParser()]
