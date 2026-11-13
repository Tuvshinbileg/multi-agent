"""ApplicantService and InfoService against an AsyncMock unit of work (A1's repositories are not needed)."""

from datetime import date
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.fernet import Fernet

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationSummary
from src.domain.shared.exceptions import ExternalServiceError, NotFoundError, ValidationError
from src.domain.shared.register import RegisterNo
from src.infra.adapters.khur import KhurMockAdapter
from src.infra.adapters.zms import ZmsMockAdapter
from src.infra.security.register_cipher import FernetRegisterCipher
from src.infra.services.applicant_service import ApplicantService
from src.infra.services.info_service import InfoService

CIPHER = FernetRegisterCipher(Fernet.generate_key().decode(), "hash-key")
REG = "СХ93042863"


def make_uow() -> Any:
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    uow.__aexit__.return_value = None
    return uow


def applicant() -> Applicant:
    return Applicant(
        id=7,
        last_name="Батсүх",
        first_name="Номин",
        register_masked="СХ****63",
        phone="99181234",
        employment_type="self_employed",
        monthly_income=2_200_000,
        customer_since=date(2022, 6, 29),
        active_loans=1,
        overdue_loans=1,
    )


def application(app_id: int = 1040) -> Application:
    return Application(
        id=app_id,
        applicant_id=7,
        loan_type="auto",
        amount=32_000_000,
        term_months=48,
        status="in_review",
        submitted_at=date(2026, 10, 22),
        employment_type="self_employed",
        monthly_income=2_200_000,
    )


# ---------------------------------------------------------------- lookup


async def test_lookup_finds_by_hash_never_by_plain_register() -> None:
    uow = make_uow()
    uow.applicants.get_by_register_hash.return_value = applicant()
    summary = ApplicationSummary(
        id=1040,
        applicant_id=7,
        applicant_name="Батсүх Номин",
        loan_type="auto",
        amount=32_000_000,
        term_months=48,
        status="in_review",
        submitted_at=date(2026, 10, 22),
    )
    uow.applications.list_for_applicant.return_value = [summary]

    found = await ApplicantService(uow, CIPHER).lookup(" сх93042863 ")

    uow.applicants.get_by_register_hash.assert_awaited_once_with(CIPHER.lookup_hash(RegisterNo(REG)))
    uow.applications.list_for_applicant.assert_awaited_once_with(7)
    assert found.applicant.register_masked == "СХ****63"
    assert found.applications == [summary]
    uow.commit.assert_not_awaited()


async def test_lookup_invalid_register_is_422_before_db() -> None:
    uow = make_uow()
    with pytest.raises(ValidationError) as e:
        await ApplicantService(uow, CIPHER).lookup("abc")
    assert set(e.value.errors) == {"register_no"}
    uow.__aenter__.assert_not_awaited()


async def test_lookup_unknown_is_404() -> None:
    uow = make_uow()
    uow.applicants.get_by_register_hash.return_value = None
    with pytest.raises(NotFoundError):
        await ApplicantService(uow, CIPHER).lookup("УБ00000000")


# ---------------------------------------------------------------- info


def info_service(uow: Any, adapters: Any = None) -> InfoService:
    return InfoService(uow, CIPHER, adapters or [ZmsMockAdapter(), KhurMockAdapter()])


async def test_fetch_without_case_does_not_touch_db() -> None:
    uow = make_uow()
    result = await info_service(uow).fetch("zms", REG)
    assert result.subject.register_masked == "СХ****63" and result.application_id is None
    uow.__aenter__.assert_not_awaited()


async def test_fetch_for_own_case_saves_and_audits() -> None:
    uow = make_uow()
    uow.applications.get.return_value = application()
    uow.applicants.get_register_token.return_value = CIPHER.encrypt(RegisterNo(REG))

    result = await info_service(uow).fetch("khur", REG, application_id=1040)

    assert result.application_id == 1040
    uow.info_pulls.save.assert_awaited_once_with(1040, result)
    entry = uow.audit.add.await_args.args[0]
    assert entry.action == "info.fetched" and entry.application_id == 1040
    assert REG not in repr(entry)
    uow.commit.assert_awaited_once()


async def test_fetch_for_another_applicants_case_is_not_saved() -> None:
    uow = make_uow()
    uow.applications.get.return_value = application()
    uow.applicants.get_register_token.return_value = CIPHER.encrypt(RegisterNo("УБ95031412"))

    result = await info_service(uow).fetch("zms", REG, application_id=1040)

    assert result.application_id is None
    uow.info_pulls.save.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.parametrize("source", [None, "", "bank"])
async def test_fetch_needs_a_known_source(source: Any) -> None:
    with pytest.raises(ValidationError) as e:
        await info_service(make_uow()).fetch(source, REG)
    assert e.value.errors == {"source": "Эх сурвалжаа сонгоно уу."}


async def test_fetch_bad_register_and_unknown_register() -> None:
    with pytest.raises(ValidationError) as e:
        await info_service(make_uow()).fetch("zms", "abc")
    assert set(e.value.errors) == {"register_no"}
    with pytest.raises(NotFoundError):
        await info_service(make_uow()).fetch("zms", "УБ00000000")


async def test_fetch_for_case_uses_register_on_file() -> None:
    uow = make_uow()
    uow.applications.get.return_value = application()
    uow.applicants.get_register_token.return_value = CIPHER.encrypt(RegisterNo(REG))

    result = await info_service(uow).fetch_for_case(1040, "zms")

    uow.applicants.get_register_token.assert_awaited_once_with(7)
    assert result.application_id == 1040 and result.subject.full_name == "Батсүх Номин"
    uow.info_pulls.save.assert_awaited_once()
    uow.commit.assert_awaited_once()


async def test_fetch_for_missing_case_is_404() -> None:
    uow = make_uow()
    uow.applications.get.return_value = None
    with pytest.raises(NotFoundError):
        await info_service(uow).fetch_for_case(9999, "zms")


async def test_fetch_for_case_source_failure_does_not_commit() -> None:
    uow = make_uow()
    uow.applications.get.return_value = application()
    uow.applicants.get_register_token.return_value = CIPHER.encrypt(RegisterNo(REG))
    broken = MagicMock(source="zms")
    broken.fetch = AsyncMock(side_effect=ExternalServiceError("ЗМС: timeout"))

    with pytest.raises(ExternalServiceError):
        await info_service(uow, [broken]).fetch_for_case(1040, "zms")
    uow.commit.assert_not_awaited()
