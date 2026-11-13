"""IStatementService: validate the upload, parse it with the bank's parser, analyse, save on the case, raise alerts."""

import asyncio
import logging
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from src.domain.modules.case.entity import AuditEntry
from src.domain.modules.case.service import ICaseService
from src.domain.modules.statement.entity import DocFocus, StatementAnalysis, Transaction
from src.domain.modules.statement.exceptions import StatementNotFoundError
from src.domain.modules.statement.rules import analyse, statement_alerts
from src.domain.modules.statement.service import IStatementParser, IStatementService
from src.domain.shared.codes import BANKS, STATEMENT_MAX_MB, Bank
from src.domain.shared.exceptions import ValidationError
from src.domain.shared.unit_of_work import IUnitOfWork

log = logging.getLogger("los.statements")

# Same texts as the frontend mock (statements/analyze/route.ts).
NO_BANK = "Банкаа сонгоно уу."
NO_FILE = "Дансны хуулгын PDF файлаа оруулна уу."
TOO_BIG = f"Файлын хэмжээ {STATEMENT_MAX_MB}MB-аас ихгүй байна."
NOT_PDF = "Зөвхөн PDF файл оруулна уу."
MAX_BYTES = STATEMENT_MAX_MB * 1024 * 1024


def validate_upload(bank: str, pdf: bytes | None) -> None:
    """The mock's checks, in its order: bank, then file present, size, PDF signature."""
    if bank not in BANKS:
        raise ValidationError({"bank": NO_BANK})
    if not pdf:
        raise ValidationError({"file": NO_FILE})
    if len(pdf) > MAX_BYTES:
        raise ValidationError({"file": TOO_BIG})
    if not pdf.startswith(b"%PDF-"):
        raise ValidationError({"file": NOT_PDF})


class StatementService(IStatementService):
    def __init__(
        self,
        uow: IUnitOfWork,
        case_service: ICaseService,
        parsers: Mapping[Bank, IStatementParser],
        new_id: Callable[[], str] = lambda: str(uuid.uuid4()),
    ) -> None:
        self._uow = uow
        self._cases = case_service
        self._parsers = parsers
        self._new_id = new_id

    async def analyze(
        self, *, bank: Bank, file_name: str, pdf: bytes, application_id: int | None = None
    ) -> StatementAnalysis:
        validate_upload(bank, pdf)
        parser = self._parsers.get(bank)
        if parser is None:  # a bank in BANKS without a registered parser
            raise ValidationError({"bank": NO_BANK})
        parsed = await asyncio.to_thread(parser.parse, pdf)  # pdfminer is CPU-bound and sync
        analysis = analyse(parsed, statement_id=self._new_id(), file_name=file_name)
        if application_id is None:
            return analysis

        async with self._uow as uow:
            # Like the mock: an unknown case is ignored, the analysis is still returned (just not saved).
            if await uow.applications.get(application_id) is None:
                return analysis
            analysis.application_id = application_id
            await uow.statements.save(analysis)
            await uow.audit.add(
                AuditEntry(
                    application_id=application_id,
                    action="statement.analyzed",
                    at=datetime.now(UTC),
                    data={
                        "statement_id": analysis.id,
                        "bank": bank,
                        "period": f"{analysis.period_from}/{analysis.period_to}",
                        "transaction_count": analysis.transaction_count,
                    },
                )
            )
            await uow.commit()
        alerts = statement_alerts(analysis)
        if alerts:
            await self._cases.raise_alerts(application_id, alerts)
        log.info("statement %s saved on case %s (%d alerts)", analysis.id, application_id, len(alerts))
        return analysis

    async def list_for_case(self, application_id: int) -> list[StatementAnalysis]:
        async with self._uow as uow:
            return await uow.statements.list_for_case(application_id)

    async def transactions(self, application_id: int, focus: DocFocus) -> list[Transaction]:
        """Lines of `focus.doc` (default: the case's latest statement) passing the focus filters."""
        async with self._uow as uow:
            if focus.doc:
                statement = await uow.statements.get(focus.doc)
                if statement is None or statement.application_id != application_id:
                    raise StatementNotFoundError("Хуулга олдсонгүй.")
            else:
                statements = await uow.statements.list_for_case(application_id)
                if not statements:
                    return []
                statement = statements[0]
        return [t for t in statement.transactions if t.matches(focus)]
