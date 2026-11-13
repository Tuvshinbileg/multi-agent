"""Bank statement PDF parsers (IStatementParser per Bank)."""

from src.infra.adapters.statement_parsers.registry import default_parsers, parser_registry
from src.infra.adapters.statement_parsers.table_parser import TableStatementParser

__all__ = ["TableStatementParser", "default_parsers", "parser_registry"]
