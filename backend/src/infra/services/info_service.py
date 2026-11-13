"""ЗМС / ХУР pulls: officer-typed (InfoFetch) and per case (register taken from the case server-side)."""

import dataclasses
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from src.domain.modules.application.exceptions import ApplicationNotFoundError
from src.domain.modules.case.entity import AuditEntry
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.external_info.exceptions import InfoNotFoundError
from src.domain.modules.external_info.service import IExternalInfoAdapter, IInfoService
from src.domain.shared.codes import INFO_SOURCES, InfoSource
from src.domain.shared.exceptions import ValidationError
from src.domain.shared.register import IRegisterCipher, RegisterNo
from src.domain.shared.unit_of_work import IUnitOfWork

log = logging.getLogger("los.info")

SOURCE_REQUIRED = "Эх сурвалжаа сонгоно уу."


def _now() -> datetime:
    return datetime.now(UTC)


class InfoService(IInfoService):
    def __init__(
        self,
        uow: IUnitOfWork,
        cipher: IRegisterCipher,
        adapters: Iterable[IExternalInfoAdapter],
        clock: Callable[[], datetime] = _now,
    ):
        self._uow = uow
        self._cipher = cipher
        self._adapters: dict[str, IExternalInfoAdapter] = {a.source: a for a in adapters}
        self._clock = clock

    def _adapter(self, source: str | None) -> IExternalInfoAdapter:
        if not source or source not in INFO_SOURCES or source not in self._adapters:
            raise ValidationError({"source": SOURCE_REQUIRED})
        return self._adapters[source]

    async def _pull(self, adapter: IExternalInfoAdapter, register: RegisterNo) -> InfoFetchResult:
        result = await adapter.fetch(register)  # ExternalServiceError propagates (→ 502)
        if result is None:
            raise InfoNotFoundError("not found")
        return result

    async def _save(self, uow: IUnitOfWork, application_id: int, result: InfoFetchResult) -> InfoFetchResult:
        saved = dataclasses.replace(result, application_id=application_id)
        await uow.info_pulls.save(application_id, saved)
        await uow.audit.add(
            AuditEntry(
                application_id=application_id,
                action="info.fetched",
                at=self._clock(),
                data={"source": saved.source, "fetched_at": saved.fetched_at},
            )
        )
        return saved

    async def fetch(self, source: InfoSource, register_no: str, application_id: int | None = None) -> InfoFetchResult:
        adapter = self._adapter(source)
        register = RegisterNo.parse(register_no)
        result = await self._pull(adapter, register)
        if application_id is None:
            return result
        # Pulled from inside a case: keep it on the case only when the register is that case's applicant's.
        async with self._uow as uow:
            application = await uow.applications.get(application_id)
            if application is None:
                return result
            token = await uow.applicants.get_register_token(application.applicant_id)
            if token is None or self._cipher.decrypt(token) != register:
                return result
            saved = await self._save(uow, application_id, result)
            await uow.commit()
        log.info("info.fetched source=%s application_id=%s", source, application_id)
        return saved

    async def fetch_for_case(self, application_id: int, source: InfoSource) -> InfoFetchResult:
        adapter = self._adapter(source)
        async with self._uow as uow:
            application = await uow.applications.get(application_id)
            if application is None:
                raise ApplicationNotFoundError("not found")
            token = await uow.applicants.get_register_token(application.applicant_id)
            if token is None:
                raise ApplicationNotFoundError("not found")
            register = self._cipher.decrypt(token)
            result = await self._pull(adapter, register)
            saved = await self._save(uow, application_id, result)
            await uow.commit()
        log.info("info.fetched source=%s application_id=%s", source, application_id)
        return saved
