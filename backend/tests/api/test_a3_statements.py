"""POST /api/statements/analyze and GET /api/cases/{id}/statements against the mock's contract.

Builds its own app (create_app + statement router + overridden service) so it runs before the lead wires A3.
"""

import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from dependency_injector import providers
from fastapi import FastAPI

from src.api.path import statements
from src.api.schemas.statement import StatementAnalysisResponse
from src.domain.modules.agents.service import IEvidenceFollowUp
from src.domain.modules.case.service import ICaseService
from src.domain.modules.statement.rules import analyse
from src.domain.modules.statement.service import IStatementService
from src.infra.adapters.statement_parsers import parser_registry
from src.infra.services.statement_service import StatementService
from tests.domain.statement.mock_lines import mock_statement
from tests.infra.services.test_a3_statement_service import FakeUow
from tests.infra.statement_parsers.pdfgen import make_pdf

FIXTURES = Path(__file__).parents[1] / "contract" / "fixtures"


def _fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return data


def statement_pdf(seed: float = 0.9) -> bytes:
    rows = [
        [str(r["date"]), str(r["description"]), f"{r['amount']:,}", f"{r['balance']:,}"]
        for r in mock_statement(seed).lines
    ]
    header = ["Огноо", "Гүйлгээний утга", "Дүн", "Үлдэгдэл"]
    title = [["Хаан банк — Дансны хуулга"], ["Хугацаа: 2026-05-01 – 2026-10-31"], []]
    pages = [[*title, header, *rows[:40]], [header, *rows[40:]]]
    return make_pdf(pages, columns=[30, 100, 380, 470], grid=True)


@pytest.fixture
def uow() -> FakeUow:
    return FakeUow()


@pytest.fixture
def cases() -> AsyncMock:
    return AsyncMock(spec=ICaseService)


@pytest.fixture
def service(uow: FakeUow, cases: AsyncMock) -> IStatementService:
    return StatementService(uow, cases, parser_registry())  # type: ignore[arg-type]


@pytest.fixture
def followup() -> AsyncMock:
    return AsyncMock(spec=IEvidenceFollowUp)


@pytest.fixture
def a3_app(
    migrated_url: str, monkeypatch: pytest.MonkeyPatch, service: IStatementService, followup: AsyncMock
) -> Iterator[FastAPI]:
    from src.config.dependency import Container
    from src.config.settings import get_settings
    from src.main import create_app

    monkeypatch.setenv("DATABASE_URL", migrated_url)
    get_settings.cache_clear()
    container = Container()
    container.statement_service.override(providers.Object(service))
    container.evidence_followup.override(providers.Object(followup))
    app = create_app(container)
    if not any(getattr(r, "path", "") == "/api/statements/analyze" for r in app.routes):  # until the lead wires it
        app.include_router(statements.router, prefix="/api")
    yield app
    container.statement_service.reset_override()
    container.evidence_followup.reset_override()
    get_settings.cache_clear()


@pytest.fixture
async def http(a3_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=a3_app), base_url="http://test") as c:
        yield c


async def _post(http: httpx.AsyncClient, form: dict[str, str], name: str, content: bytes) -> httpx.Response:
    return await http.post("/api/statements/analyze", data=form, files={"file": (name, content, "application/pdf")})


async def test_analyze_a_pdf(http: httpx.AsyncClient, uow: FakeUow) -> None:
    r = await _post(http, {"bank": "khan"}, "khan.pdf", statement_pdf())
    assert r.status_code == 200, r.text
    body = r.json()
    StatementAnalysisResponse.model_validate(body)
    # Same keys as the mock's response; optional keys left out like the mock does.
    mock_body = _fixture("statements_analyze_200")["body"]
    assert set(body) == set(mock_body) - {"application_id"}
    assert body["file_name"] == "khan.pdf"
    assert (body["period_from"], body["period_to"]) == ("2026-05-01", "2026-10-31")
    expected = analyse(mock_statement(0.9).parsed(), statement_id=body["id"], file_name="khan.pdf")
    assert body["avg_inflow"] == expected.avg_inflow
    assert body["transaction_count"] == expected.transaction_count
    assert [f["label"] for f in body["flags"]] == [f.label for f in expected.flags]
    assert all("transaction_ids" not in f or f["transaction_ids"] for f in body["flags"])
    uow.statements.save.assert_not_called()


async def test_unknown_case_saves_nothing_and_schedules_nothing(
    http: httpx.AsyncClient, uow: FakeUow, followup: AsyncMock
) -> None:
    uow.applications.get.return_value = None
    r = await _post(http, {"bank": "khan", "application_id": "9999"}, "khan.pdf", statement_pdf())
    assert r.status_code == 200 and "application_id" not in r.json()
    followup.run.assert_not_called()


async def test_analyze_for_a_case_saves_and_raises_alerts(
    http: httpx.AsyncClient, uow: FakeUow, cases: AsyncMock, followup: AsyncMock
) -> None:
    uow.applications.get.return_value = object()
    r = await _post(http, {"bank": "khan", "application_id": "1023"}, "khan.pdf", statement_pdf())
    assert r.status_code == 200, r.text
    assert r.json()["application_id"] == 1023
    uow.statements.save.assert_awaited_once()
    cases.raise_alerts.assert_awaited_once()
    followup.run.assert_awaited_once_with(1023, "statement")  # Evidence Analyst after the response


async def test_not_a_pdf_matches_the_mock_fixture(http: httpx.AsyncClient) -> None:
    fx = _fixture("statements_analyze_422")
    r = await _post(http, fx["request"]["form"], fx["request"]["file"], b"hello")
    assert (r.status_code, r.json()) == (fx["status"], fx["body"])


@pytest.mark.parametrize(
    ("form", "files", "errors"),
    [
        ({}, {"file": ("k.pdf", b"%PDF-1.4")}, {"bank": "Банкаа сонгоно уу."}),
        ({"bank": "nope"}, {"file": ("k.pdf", b"%PDF-1.4")}, {"bank": "Банкаа сонгоно уу."}),
        ({"bank": "khan"}, None, {"file": "Дансны хуулгын PDF файлаа оруулна уу."}),
        ({"bank": "khan"}, {"file": ("k.pdf", b"")}, {"file": "Дансны хуулгын PDF файлаа оруулна уу."}),
    ],
)
async def test_form_errors(
    http: httpx.AsyncClient, form: dict[str, str], files: dict[str, Any] | None, errors: dict[str, str]
) -> None:
    r = await http.post("/api/statements/analyze", data=form, files=files)
    assert (r.status_code, r.json()) == (422, {"errors": errors})


async def test_unparseable_pdf_is_a_file_error(http: httpx.AsyncClient) -> None:
    r = await _post(http, {"bank": "golomt"}, "g.pdf", make_pdf([[["Сайн байна уу"]]], columns=[30]))
    assert r.status_code == 422
    assert r.json() == {
        "errors": {"file": "Голомт банкны хуулгаас гүйлгээ олдсонгүй. Банкаа зөв сонгосон эсэхээ шалгана уу."}
    }


async def test_case_statements(http: httpx.AsyncClient, uow: FakeUow) -> None:
    uow.statements.list_for_case.return_value = []
    r = await http.get("/api/cases/1031/statements")
    assert (r.status_code, r.json()) == (200, _fixture("case_statements_200")["body"])

    saved = analyse(mock_statement(0.1).parsed(), statement_id="s1", file_name="k.pdf", application_id=1031)
    uow.statements.list_for_case.return_value = [saved]
    r = await http.get("/api/cases/1031/statements")
    assert r.status_code == 200
    [body] = r.json()
    assert (body["id"], body["application_id"], body["salary"]) == ("s1", 1031, None)
    assert body["flags"][0] == {"label": "Тогтмол цалингийн орлого илрээгүй", "tone": "warning"}
    uow.statements.list_for_case.assert_awaited_with(1031)


async def test_non_numeric_application_id_means_none(a3_app: FastAPI) -> None:
    svc = AsyncMock(spec=IStatementService)
    svc.analyze.return_value = analyse(mock_statement(0.5).parsed(), statement_id="s", file_name="k.pdf")
    container = a3_app.state.container
    with container.statement_service.override(providers.Object(svc)):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=a3_app), base_url="http://test") as c:
            r = await _post(c, {"bank": "khan", "application_id": "abc"}, "k.pdf", b"%PDF-1.4")
    assert r.status_code == 200
    assert svc.analyze.await_args.kwargs["application_id"] is None
