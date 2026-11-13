"""ЗМС / ХУР adapters: the mocks reproduce the frontend mock (contract fixtures); the HTTP skeleton's failure modes."""

import dataclasses
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from src.domain.shared.exceptions import ExternalServiceError
from src.domain.shared.register import RegisterNo
from src.infra.adapters.khur import KhurHttpAdapter, KhurMockAdapter, make_khur_adapter
from src.infra.adapters.khur.mock_adapter import decode_register
from src.infra.adapters.zms import ZmsHttpAdapter, ZmsMockAdapter, make_zms_adapter

FIXTURES = Path(__file__).parents[2] / "contract" / "fixtures"


def fixture_body(name: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["body"]
    body.pop("application_id", None)
    return body


def as_json(result: Any) -> dict[str, Any]:
    """dataclass → the mock's JSON (None-valued optional keys are absent there)."""

    def strip(v: Any) -> Any:
        if isinstance(v, dict):
            return {k: strip(x) for k, x in v.items() if x is not None}
        if isinstance(v, list):
            return [strip(x) for x in v]
        return v

    body: dict[str, Any] = strip(dataclasses.asdict(result))
    return body


CLOCK = "2026-11-05 14:58"


@pytest.mark.parametrize(
    ("adapter", "register", "fixture"),
    [
        (ZmsMockAdapter(clock=lambda: CLOCK), "СХ93042863", "case_info_zms_200"),
        (KhurMockAdapter(clock=lambda: CLOCK), "УЕ90120991", "case_info_khur_200"),
        (KhurMockAdapter(clock=lambda: CLOCK), "СХ93042863", "info_fetch_khur_200"),
    ],
)
async def test_mock_matches_frontend_fixture(adapter: Any, register: str, fixture: str) -> None:
    result = await adapter.fetch(RegisterNo(register))
    assert as_json(result) == fixture_body(fixture)


async def test_mock_uses_applicants_latest_application() -> None:
    # УБ95031412 has #1023 (2026-10-21, 2.8M) and #958 (2025-11-03, 2.4M): the newest wins.
    result = await KhurMockAdapter().fetch(RegisterNo("УБ95031412"))
    assert result is not None and result.income == 2_800_000


async def test_mock_unknown_register_is_none() -> None:
    assert await ZmsMockAdapter().fetch(RegisterNo("УБ00000000")) is None
    assert await KhurMockAdapter().fetch(RegisterNo("УБ00000000")) is None


async def test_khur_pensioner_and_2000s_register() -> None:
    assert decode_register("БЗ01110508") == ("1901-11-05", "Эмэгтэй")
    assert decode_register("ӨМ01310508") == ("2001-11-05", "Эмэгтэй")
    result = await KhurMockAdapter().fetch(RegisterNo("ДГ61021825"))
    assert result is not None
    assert result.sections[0].title.startswith("Тэтгэвр")
    assert result.income == 950_000


def test_factories_pick_mock_or_http() -> None:
    assert isinstance(make_zms_adapter("mock", None, 5), ZmsMockAdapter)
    assert isinstance(make_khur_adapter("http", "http://khur", 5), KhurHttpAdapter)
    with pytest.raises(ValueError):
        make_zms_adapter("http", None, 5)


# ---------------------------------------------------------------- HTTP skeleton


def _payload() -> dict[str, Any]:
    return {**fixture_body("case_info_zms_200"), "source": "zms"}


def _adapter(handler: Any, cls: Any = ZmsHttpAdapter) -> Any:
    return cls("http://source.test", timeout_s=1, retries=2, backoff_s=0, transport=httpx.MockTransport(handler))


async def test_http_success_keeps_register_out_of_url() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=_payload())

    result = await _adapter(handler).fetch(RegisterNo("СХ93042863"))
    assert result is not None and result.subject.register_masked == "СХ****63"
    assert "СХ93042863" not in str(seen[0].url)
    assert json.loads(seen[0].content) == {"register_no": "СХ93042863"}


async def test_http_404_is_none() -> None:
    assert await _adapter(lambda _: httpx.Response(404), KhurHttpAdapter).fetch(RegisterNo("СХ93042863")) is None


async def test_http_retries_transient_errors() -> None:
    calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("slow", request=req)
        if calls == 2:
            return httpx.Response(503)
        return httpx.Response(200, json=_payload())

    assert await _adapter(handler).fetch(RegisterNo("СХ93042863")) is not None
    assert calls == 3


async def test_http_gives_up_with_external_service_error(caplog: pytest.LogCaptureFixture) -> None:
    calls = 0

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectTimeout("down", request=req)

    with pytest.raises(ExternalServiceError):
        await _adapter(handler).fetch(RegisterNo("СХ93042863"))
    assert calls == 3
    assert "СХ93042863" not in caplog.text


@pytest.mark.parametrize(
    "response",
    [httpx.Response(400), httpx.Response(200, text="not json"), httpx.Response(200, json={"unexpected": 1})],
)
async def test_http_bad_answers_are_external_service_errors(response: httpx.Response) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return response

    with pytest.raises(ExternalServiceError):
        await _adapter(handler).fetch(RegisterNo("СХ93042863"))
    assert calls == 1  # not retried
