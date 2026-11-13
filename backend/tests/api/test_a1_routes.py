"""A1 routers end-to-end on the seeded demo database: real services + SQLAlchemy unit of work via Container overrides.

Replays the contract fixtures (applications_create_*, case_*) and compares bodies with the mock's.
"""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from dependency_injector import providers
from fastapi import FastAPI

from scripts.seed import seed
from src.api.path import applications, cases, portfolio
from src.config.dependency import Container
from src.domain.modules.scoring.scoring_service import ScoringService
from src.infra.database.alchemist.modules.case.repository import info_from_payload
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.services.application_service import ApplicationService
from src.infra.services.case_service import CaseService
from src.infra.services.portfolio_service import PortfolioService

FIXTURES = Path(__file__).parents[1] / "contract" / "fixtures"


def load(name: str) -> dict[str, Any]:
    fx: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return fx


def wire_a1(app: FastAPI) -> Container:
    """What the lead adds to dependency.py / main.py, done on the test's container."""
    c: Container = app.state.container
    uow = providers.Factory(SqlAlchemyUnitOfWork, session_factory=c.database.provided.session_factory)
    c.application_service.override(
        providers.Factory(ApplicationService, uow=uow, register_cipher=c.register_cipher, scoring=c.scoring_service)
    )
    c.case_service.override(providers.Factory(CaseService, uow=uow))
    c.portfolio_service.override(providers.Factory(PortfolioService, uow=uow))
    for r in (applications.router, cases.router, portfolio.router):
        app.include_router(r, prefix="/api")
    c.wire(modules=[applications, cases, portfolio])
    return c


@pytest.fixture
async def api(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    c = wire_a1(app)
    await seed(c.database(), c.register_cipher(), ScoringService())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def replay(api: httpx.AsyncClient, name: str) -> tuple[dict[str, Any], httpx.Response]:
    fx = load(name)
    r = await api.request(fx["method"], fx["path"], json=fx["request"])
    assert r.status_code == fx["status"], r.text
    return fx, r


@pytest.mark.parametrize(
    "name",
    ["applications_create_422", "case_assessment_200", "case_assessment_404", "case_progress_200"],
)
async def test_same_body_as_mock(api: httpx.AsyncClient, name: str) -> None:
    fx, r = await replay(api, name)
    assert r.json() == fx["body"]


async def test_create_application(api: httpx.AsyncClient) -> None:
    fx, r = await replay(api, "applications_create_201")
    body = r.json()
    assert body.pop("id") == 1048  # after the demo ids; the mock's counter differs
    expected = dict(fx["body"])
    expected.pop("id")
    assert body == expected
    progress = (await api.get("/api/cases/1048/progress")).json()
    assert progress["current_step"] == "data_fetch" and progress["events"][0]["step"] == "received"
    alerts = (await api.get("/api/cases/1048/alerts")).json()
    assert [a["id"] for a in alerts] == ["rule-tenure-1048"]  # a new customer


async def test_create_application_missing_fields_get_form_messages(api: httpx.AsyncClient) -> None:
    r = await api.post("/api/applications", json={"loan_type": "salary", "term_months": 30})
    assert r.status_code == 422
    errors = r.json()["errors"]
    assert errors["last_name"] == "Овог оруулна уу." and errors["phone"] == "Утасны дугаар 8 оронтой байна."
    assert errors["term_months"] == "Хугацаа 3–24 сар байна."
    r = await api.post("/api/applications", json={**load("applications_create_201")["request"], "loan_type": "boat"})
    assert r.status_code == 422 and "loan_type" in r.json()["errors"]


async def test_alerts_resolve_then_list(api: httpx.AsyncClient) -> None:
    _, r = await replay(api, "case_alert_resolve_200")
    assert r.json() == {"ok": True}
    fx, r = await replay(api, "case_alerts_get_200")
    got, expected = r.json(), fx["body"]
    # The server stamps the resolution time itself (audit), so only "at" differs from the mock.
    assert got[0]["resolution"].pop("at").endswith("Z")
    expected[0]["resolution"].pop("at")
    assert got == expected


async def test_alert_resolve_errors(api: httpx.AsyncClient) -> None:
    body = {**load("case_alert_resolve_200")["request"], "reason": " "}
    r = await api.post("/api/cases/1040/alerts", json=body)
    assert r.status_code == 422 and r.json() == {"errors": {"reason": "Шалтгаан заавал оруулна."}}
    r = await api.post("/api/cases/1/alerts", json={**body, "reason": "x"})
    assert r.status_code == 404 and r.json() == {"error": "not found"}
    assert (await api.get("/api/cases/1/alerts")).status_code == 404


async def test_case_applicant_with_saved_info(api: httpx.AsyncClient, app: FastAPI) -> None:
    fx = load("case_applicant_200")
    c: Container = app.state.container
    uow = SqlAlchemyUnitOfWork(c.database().session_factory)
    async with uow:
        for payload in fx["body"]["info"].values():
            await uow.info_pulls.save(1040, info_from_payload(payload))
        await uow.commit()
    r = await api.get(fx["path"])
    assert r.status_code == 200 and r.json() == fx["body"]
    history = (await api.get("/api/cases/1023/applicant")).json()["history"]
    assert history == [
        {
            "id": 958,
            "loan_type": "salary",
            "amount": 4_000_000,
            "term_months": 12,
            "status": "approved",
            "submitted_at": "2025-11-03",
        }
    ]


async def test_list_applications(api: httpx.AsyncClient) -> None:
    r = await api.get("/api/applications")
    body = r.json()
    assert body["total"] == 9 and body["items"][0] == {
        "id": 1047,
        "applicant": "Цэрэндорж Ариунболд",
        "loan_type": "consumer",
        "amount": 2_000_000,
        "term_months": 18,
        "status": "new",
        "submitted_at": "2026-10-23",
    }
    week = (await api.get("/api/applications?status=new&status=in_review&week=2026-10-19")).json()
    assert sorted(i["id"] for i in week["items"]) == [1023, 1031, 1036, 1040, 1044, 1047]
    page = (await api.get("/api/applications?limit=2&offset=1&loan_type=consumer")).json()
    assert page["total"] == 3 and [i["id"] for i in page["items"]] == [1023, 1018]
    assert [i["id"] for i in (await api.get("/api/applications?q=%231040")).json()["items"]] == [1040]
    assert (await api.get("/api/applications?status=bogus")).status_code == 422
    r = await api.get("/api/applications?week=nope")
    assert r.status_code == 422 and "week" in r.json()["errors"]


async def test_application_detail_is_masked(api: httpx.AsyncClient) -> None:
    r = await api.get("/api/applications/1040")
    assert r.json() == {
        "id": 1040,
        "applicant": "Батсүх Номин",
        "register_masked": "СХ****63",
        "phone": "9918****",
        "employment_type": "self_employed",
        "monthly_income": 2_200_000,
        "customer_since": "2022-06-29",
        "active_loans": 1,
        "overdue_loans": 1,
        "loan_type": "auto",
        "amount": 32_000_000,
        "term_months": 48,
        "status": "in_review",
        "submitted_at": "2026-10-22",
    }
    assert "93042863" not in r.text
    r = await api.get("/api/applications/1")
    assert r.status_code == 404 and r.json() == {"error": "not found"}


async def test_portfolio(api: httpx.AsyncClient) -> None:
    body = (await api.get("/api/portfolio")).json()
    assert body["months"] == ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    assert set(body) == {"months", "disbursed_mln", "counts", "npl_pct"}
    assert len((await api.get("/api/portfolio?months=3")).json()["counts"]) == 3
    assert (await api.get("/api/portfolio?months=0")).status_code == 422
