"""A2 routers end-to-end: Container overrides with the real services + mock adapters and an AsyncMock unit of work.

Replays the contract fixtures (lookup_*, info_fetch_*, case_info_*, advice_200) and compares bodies with the mock's.
"""

import json
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from dependency_injector import providers

from src.api.path import advice, applicants, info
from src.config.dependency import Container
from src.domain.modules.agents.service import IEvidenceFollowUp
from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationSummary
from src.domain.modules.external_info.service import IInfoService
from src.domain.shared.exceptions import ExternalServiceError
from src.domain.shared.register import RegisterNo
from src.infra.adapters.khur import KhurMockAdapter
from src.infra.adapters.zms import ZmsMockAdapter
from src.infra.services.advice_service import AdviceService
from src.infra.services.applicant_service import ApplicantService
from src.infra.services.info_service import InfoService
from src.main import create_app

FIXTURES = Path(__file__).parents[1] / "contract" / "fixtures"
CLOCK = "2026-11-05 14:58"

# The mock's people (frontend/src/lib/mock/data.ts) as the DB would hold them after A1's seed.
CASES = {1040: ("СХ93042863", 7), 1044: ("УЕ90120991", 8)}


def load(name: str) -> dict[str, Any]:
    fx: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return fx


def make_uow(cipher: Any) -> Any:
    uow = AsyncMock()
    uow.__aenter__.return_value = uow
    uow.__aexit__.return_value = None
    tokens = {applicant_id: cipher.encrypt(RegisterNo(reg)) for reg, applicant_id in CASES.values()}

    async def get_application(app_id: int) -> Application | None:
        if app_id not in CASES:
            return None
        return Application(
            id=app_id,
            applicant_id=CASES[app_id][1],
            loan_type="auto",
            amount=32_000_000,
            term_months=48,
            employment_type="salaried",
            monthly_income=1,
        )

    batbayar = Applicant(
        id=1,
        last_name="Ганбаатар",
        first_name="Бат-Эрдэнэ",
        register_masked="УБ****12",
        phone="99112345",
        employment_type="salaried",
        monthly_income=2_800_000,
        customer_since=date(2021, 4, 12),
        active_loans=1,
        overdue_loans=0,
    )
    lookup_hash = cipher.lookup_hash(RegisterNo("УБ95031412"))

    async def by_hash(h: str) -> Applicant | None:
        return batbayar if h == lookup_hash else None

    def row(app_id: int, loan_type: Any, amount: int, term: int, status: Any, at: date) -> ApplicationSummary:
        return ApplicationSummary(
            id=app_id,
            applicant_id=1,
            applicant_name="Ганбаатар Бат-Эрдэнэ",
            loan_type=loan_type,
            amount=amount,
            term_months=term,
            status=status,
            submitted_at=at,
        )

    uow.applications.get.side_effect = get_application
    uow.applicants.get_register_token.side_effect = lambda applicant_id: tokens.get(applicant_id)
    uow.applicants.get_by_register_hash.side_effect = by_hash
    uow.applications.list_for_applicant.return_value = [
        row(1023, "consumer", 8_000_000, 24, "new", date(2026, 10, 21)),
        row(958, "salary", 4_000_000, 12, "approved", date(2025, 11, 3)),
    ]
    return uow


@pytest.fixture
def container() -> Container:
    return Container()


@pytest.fixture
def uow(container: Container) -> Any:
    cipher = container.register_cipher()
    uow = make_uow(cipher)
    c = container
    adapters = [ZmsMockAdapter(clock=lambda: CLOCK), KhurMockAdapter(clock=lambda: CLOCK)]
    c.applicant_service.override(providers.Object(ApplicantService(uow, cipher)))
    c.info_service.override(providers.Object(InfoService(uow, cipher, adapters)))
    c.advice_service.override(providers.Object(AdviceService(None)))
    return uow


@pytest.fixture
def followup(container: Container) -> AsyncMock:
    """The background Evidence Analyst run (never against a real database here)."""
    m = AsyncMock(spec=IEvidenceFollowUp)
    container.evidence_followup.override(providers.Object(m))
    return m


@pytest.fixture
async def client(container: Container, uow: Any, followup: AsyncMock) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(container)
    for module in (applicants, info, advice):
        app.include_router(module.router, prefix="/api")
    container.wire(modules=[applicants, info, advice])
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c
    container.unwire()


@pytest.mark.parametrize(
    "name",
    [
        "lookup_200",
        "lookup_404",
        "lookup_422",
        "info_fetch_zms_200",
        "info_fetch_khur_200",
        "info_fetch_422",
        "case_info_zms_200",
        "case_info_khur_200",
        "advice_200",
    ],
)
async def test_replays_contract_fixture(name: str, client: httpx.AsyncClient) -> None:
    fx = load(name)
    r = await client.request(fx["method"], fx["path"], json=fx["request"])
    assert r.status_code == fx["status"], r.text
    body, expected = r.json(), fx["body"]
    if name == "advice_200":
        assert len(body.pop("generated_at")) == len(expected.pop("generated_at"))
    if name.startswith("info_fetch_zms"):
        expected.pop("fetched_at"), body.pop("fetched_at")  # recorded without a fixed clock in the fixture
    assert body == expected


async def test_case_info_saves_on_case(client: httpx.AsyncClient, uow: Any, followup: AsyncMock) -> None:
    r = await client.post("/api/cases/1040/info", json={"source": "zms"})
    assert r.status_code == 200
    uow.info_pulls.save.assert_awaited_once()
    assert uow.info_pulls.save.await_args.args[0] == 1040
    assert "СХ93042863" not in r.text
    followup.run.assert_awaited_once_with(1040, "zms")  # Evidence Analyst after the response


async def test_info_fetch_follows_up_only_when_saved_on_the_case(
    client: httpx.AsyncClient, uow: Any, followup: AsyncMock
) -> None:
    other = {"source": "khur", "register_no": "УЕ90120991", "application_id": 1040}  # not 1040's applicant
    assert (await client.post("/api/info/fetch", json=other)).status_code == 200
    assert (await client.post("/api/info/fetch", json={**other, "application_id": None})).status_code == 200
    uow.info_pulls.save.assert_not_called()
    followup.run.assert_not_called()

    own = {"source": "khur", "register_no": "СХ93042863", "application_id": 1040}
    r = await client.post("/api/info/fetch", json=own)
    assert r.status_code == 200 and r.json()["application_id"] == 1040
    followup.run.assert_awaited_once_with(1040, "khur")


async def test_failed_pull_schedules_nothing(client: httpx.AsyncClient, followup: AsyncMock) -> None:
    assert (await client.post("/api/cases/9999/info", json={"source": "zms"})).status_code == 404
    followup.run.assert_not_called()


@pytest.mark.parametrize(
    ("path", "body", "status", "error"),
    [
        ("/api/cases/9999/info", {"source": "zms"}, 404, {"error": "not found"}),
        ("/api/cases/1040/info", {}, 422, {"errors": {"source": "Эх сурвалжаа сонгоно уу."}}),
        ("/api/info/fetch", {"source": "zms", "register_no": "УБ00000000"}, 404, {"error": "not found"}),
        ("/api/advice", {"kind": "zms"}, 422, {"errors": {"kind": "Буруу хүсэлт."}}),
        ("/api/advice", {"kind": "bank", "data": {"a": 1}}, 422, {"errors": {"kind": "Буруу хүсэлт."}}),
    ],
)
async def test_error_contract(client: httpx.AsyncClient, path: str, body: Any, status: int, error: Any) -> None:
    r = await client.post(path, json=body)
    assert (r.status_code, r.json()) == (status, error)


async def test_source_failure_is_502(container: Container, client: httpx.AsyncClient) -> None:
    failing = AsyncMock(spec=IInfoService)
    failing.fetch_for_case.side_effect = ExternalServiceError("ЗМС: timeout")
    container.info_service.override(providers.Object(failing))
    r = await client.post("/api/cases/1040/info", json={"source": "zms"})
    assert r.status_code == 502 and "error" in r.json()
