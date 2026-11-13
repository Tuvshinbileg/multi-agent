from types import TracebackType
from typing import Any, Self
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.domain.modules.application.repository import IApplicationRepository
from src.domain.modules.case.repository import IAuditLogRepository
from src.domain.modules.case.service import ICaseService
from src.domain.modules.statement.entity import DocFocus, StatementAnalysis
from src.domain.modules.statement.exceptions import StatementNotFoundError
from src.domain.modules.statement.repository import IStatementRepository
from src.domain.modules.statement.rules import analyse
from src.domain.modules.statement.service import IStatementParser
from src.domain.shared.exceptions import ValidationError
from src.infra.adapters.statement_parsers import parser_registry
from src.infra.services.statement_service import NO_BANK, NO_FILE, NOT_PDF, TOO_BIG, StatementService
from tests.domain.statement.mock_lines import mock_statement


class FakeUow:
    """IUnitOfWork stand-in: AsyncMock repositories, counts commits."""

    def __init__(self) -> None:
        self.applications = AsyncMock(spec=IApplicationRepository)
        self.statements = AsyncMock(spec=IStatementRepository)
        self.audit = AsyncMock(spec=IAuditLogRepository)
        self.commits = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        return None

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        return None


def _parser(seed: float = 0.9) -> MagicMock:
    p = MagicMock(spec=IStatementParser)
    p.bank = "khan"
    p.parse.return_value = mock_statement(seed).parsed()
    return p


def _service(uow: FakeUow, cases: Any = None, parser: Any = None) -> StatementService:
    return StatementService(
        uow,  # type: ignore[arg-type]
        cases or AsyncMock(spec=ICaseService),
        {"khan": parser or _parser()},
        new_id=lambda: "sid",
    )


PDF = b"%PDF-1.4 fake"


@pytest.mark.parametrize(
    ("bank", "pdf", "errors"),
    [
        ("", PDF, {"bank": NO_BANK}),
        ("unknown", PDF, {"bank": NO_BANK}),
        ("golomt", PDF, {"bank": NO_BANK}),  # a bank without a registered parser
        ("khan", b"", {"file": NO_FILE}),
        ("khan", b"hello", {"file": NOT_PDF}),
        ("khan", b"%PDF-" + b"0" * (10 * 1024 * 1024), {"file": TOO_BIG}),
    ],
)
async def test_upload_validation_matches_the_mock(bank: str, pdf: bytes, errors: dict[str, str]) -> None:
    with pytest.raises(ValidationError) as e:
        await _service(FakeUow()).analyze(bank=bank, file_name="f.pdf", pdf=pdf)  # type: ignore[arg-type]
    assert e.value.errors == errors


async def test_parser_error_propagates() -> None:
    parser = _parser()
    parser.parse.side_effect = ValidationError({"file": "bad"})
    with pytest.raises(ValidationError):
        await _service(FakeUow(), parser=parser).analyze(bank="khan", file_name="f.pdf", pdf=PDF)


async def test_without_a_case_nothing_is_saved() -> None:
    uow, cases = FakeUow(), AsyncMock(spec=ICaseService)
    a = await _service(uow, cases).analyze(bank="khan", file_name="khan.pdf", pdf=PDF)
    assert (a.id, a.file_name, a.application_id) == ("sid", "khan.pdf", None)
    uow.statements.save.assert_not_called()
    cases.raise_alerts.assert_not_called()


async def test_unknown_case_is_ignored_like_the_mock() -> None:
    uow, cases = FakeUow(), AsyncMock(spec=ICaseService)
    uow.applications.get.return_value = None
    a = await _service(uow, cases).analyze(bank="khan", file_name="khan.pdf", pdf=PDF, application_id=9999)
    assert a.application_id is None
    uow.statements.save.assert_not_called()
    assert uow.commits == 0
    cases.raise_alerts.assert_not_called()


async def test_saved_on_the_case_with_audit_and_alerts() -> None:
    uow, cases = FakeUow(), AsyncMock(spec=ICaseService)
    uow.applications.get.return_value = object()
    a = await _service(uow, cases).analyze(bank="khan", file_name="khan.pdf", pdf=PDF, application_id=1040)

    assert a.application_id == 1040
    uow.statements.save.assert_awaited_once_with(a)
    entry = uow.audit.add.await_args.args[0]
    assert (entry.application_id, entry.action, entry.data["statement_id"]) == (1040, "statement.analyzed", "sid")
    assert "register" not in str(entry.data)
    assert uow.commits == 1
    app_id, alerts = cases.raise_alerts.await_args.args
    assert app_id == 1040
    assert [x.title for x in alerts] == [f.label for f in a.flags if f.tone != "success"]
    assert all(x.id.startswith("stmt-sid-") and x.source == "statement" for x in alerts)


async def test_no_alerts_call_when_every_flag_is_fine() -> None:
    uow, cases = FakeUow(), AsyncMock(spec=ICaseService)
    uow.applications.get.return_value = object()
    parser = _parser(0.2)  # salary, saving, no loans / gambling / cash burst
    a = await _service(uow, cases, parser).analyze(bank="khan", file_name="k.pdf", pdf=PDF, application_id=1)
    assert all(f.tone == "success" for f in a.flags)
    cases.raise_alerts.assert_not_called()


def _saved(app_id: int = 1040, sid: str = "s1") -> StatementAnalysis:
    return analyse(mock_statement(0.9).parsed(), statement_id=sid, file_name="k.pdf", application_id=app_id)


async def test_list_for_case() -> None:
    uow = FakeUow()
    uow.statements.list_for_case.return_value = [_saved()]
    assert [s.id for s in await _service(uow).list_for_case(1040)] == ["s1"]
    uow.statements.list_for_case.assert_awaited_once_with(1040)


async def test_transactions_of_the_latest_statement() -> None:
    uow = FakeUow()
    uow.statements.list_for_case.return_value = [_saved(sid="new"), _saved(sid="old")]
    lines = await _service(uow).transactions(1040, DocFocus(label="Орлого", direction="in"))
    assert lines and all(t.amount > 0 for t in lines)
    gambling = await _service(uow).transactions(1040, DocFocus(label="x", categories=["Мөрийтэй тоглоом"]))
    assert [t.category for t in gambling] == ["Мөрийтэй тоглоом"] * 2


async def test_transactions_of_a_named_statement() -> None:
    uow = FakeUow()
    uow.statements.get.return_value = _saved(sid="s9")
    lines = await _service(uow).transactions(1040, DocFocus(label="x", doc="s9", ids=["t1", "t2"]))
    assert [t.id for t in lines] == ["t1", "t2"]
    uow.statements.get.assert_awaited_once_with("s9")


async def test_transactions_of_another_case_statement_is_not_found() -> None:
    uow = FakeUow()
    uow.statements.get.return_value = _saved(app_id=1, sid="s9")
    with pytest.raises(StatementNotFoundError):
        await _service(uow).transactions(1040, DocFocus(label="x", doc="s9"))


async def test_transactions_without_statements() -> None:
    uow = FakeUow()
    uow.statements.list_for_case.return_value = []
    assert await _service(uow).transactions(1040, DocFocus(label="x")) == []


def test_real_registry_is_accepted() -> None:
    StatementService(FakeUow(), AsyncMock(spec=ICaseService), parser_registry())  # type: ignore[arg-type]
