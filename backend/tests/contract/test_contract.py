"""Contract tests: the frontend mock (frontend/src/app/api/mock) is the API contract.

Fixtures are recorded from the mock by scripts/capture_contract_fixtures.py.
1. test_mock_matches_dto     — every recorded response fits our DTO exactly (extra="forbid"): the DTOs mirror domain.ts.
2. test_backend_matches_mock — the backend answers the same request with the same status and a DTO-valid body.
   Endpoints still being built are in PENDING (strict xfail). Implementing one makes its test XPASS and fail,
   so whoever implements it must remove it from PENDING — the list always shows what is left.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, TypeAdapter

from src.api.schemas.advice import AdviceResponse
from src.api.schemas.applicant import ApplicantLookupResponse
from src.api.schemas.application import CreatedApplicationResponse
from src.api.schemas.base import ErrorResponse, FieldErrorsResponse
from src.api.schemas.case import (
    AlertResolveResponse,
    CaseApplicantResponse,
    CaseAssessmentResponse,
    CaseProgressResponse,
)
from src.api.schemas.chat import ChatEventDTO
from src.api.schemas.common import TrackedAlertDTO
from src.api.schemas.info import InfoFetchResponse
from src.api.schemas.statement import StatementAnalysisResponse
from tests.api.test_a3_statements import statement_pdf

FIXTURES = Path(__file__).parent / "fixtures"

ALL = sorted(p.stem for p in FIXTURES.glob("*.json"))
CHAT = [n for n in ALL if n.startswith("chat_")]
JSON_FIXTURES = [n for n in ALL if n not in CHAT]

# Response DTO per fixture (by name prefix); status decides error shapes.
DTO: dict[str, Any] = {
    "applications_create": CreatedApplicationResponse,
    "lookup": ApplicantLookupResponse,
    "info_fetch": InfoFetchResponse,
    "case_info": InfoFetchResponse,
    "case_alerts_get": TypeAdapter(list[TrackedAlertDTO]),
    "case_alert_resolve": AlertResolveResponse,
    "case_assessment": CaseAssessmentResponse,
    "case_progress": CaseProgressResponse,
    "case_statements": TypeAdapter(list[StatementAnalysisResponse]),
    "case_applicant": CaseApplicantResponse,
    "advice": AdviceResponse,
    "statements_analyze": StatementAnalysisResponse,
}

# Not runnable here yet. Remove a name when its endpoint passes.
PENDING: set[str] = set()

# tool* alert* assessment? progress? focus? text* (done | error)
EVENT_ORDER = re.compile(r"^(tool )*(alert )*(assessment )?(progress )?(focus )?(text )*(done|error)$")


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def validate(name: str, status: int, body: Any) -> None:
    if status == 422:
        FieldErrorsResponse.model_validate(body)
    elif status >= 400:
        ErrorResponse.model_validate(body)
    else:
        dto = next(v for k, v in DTO.items() if name.startswith(k))
        if isinstance(dto, TypeAdapter):
            dto.validate_python(body)
        else:
            assert issubclass(dto, BaseModel)
            dto.model_validate(body)


def check_events(events: list[dict[str, Any]]) -> None:
    adapter: TypeAdapter[Any] = TypeAdapter(ChatEventDTO)
    for e in events:
        adapter.validate_python(e)
    order = " ".join(e["type"] for e in events)
    assert EVENT_ORDER.match(order), f"event order {order!r} breaks the SSE contract"


def test_every_fixture_has_a_dto() -> None:
    for name in JSON_FIXTURES:
        assert any(name.startswith(k) for k in DTO), f"{name}: add its DTO to DTO"


@pytest.mark.parametrize("name", JSON_FIXTURES)
def test_mock_matches_dto(name: str) -> None:
    fx = load(name)
    validate(name, fx["status"], fx["body"])


@pytest.mark.parametrize("name", CHAT)
def test_mock_chat_events(name: str) -> None:
    check_events(load(name)["events"])


def _pending(names: list[str]) -> list[Any]:
    return [
        pytest.param(n, marks=pytest.mark.xfail(strict=True, reason="Phase 1: not implemented")) if n in PENDING else n
        for n in names
    ]


@pytest.fixture
async def seeded(app: Any, client: Any) -> Any:
    """The demo data the mock starts from (cases 1040, 1018, ... and their applicants)."""
    from scripts.seed import seed

    c = app.state.container
    await seed(c.database(), c.register_cipher(), c.scoring_service())
    return client


@pytest.mark.parametrize("name", _pending(JSON_FIXTURES))
async def test_backend_matches_mock(name: str, seeded: Any) -> None:
    client = seeded
    fx = load(name)
    if name.startswith("statements_analyze"):
        req = fx["request"]
        content = statement_pdf() if req["file"].endswith(".pdf") else b"hello"
        r = await client.post(fx["path"], data=req["form"], files={"file": (req["file"], content)})
    else:
        r = await client.request(fx["method"], fx["path"], json=fx["request"])
    assert r.status_code == fx["status"], r.text
    validate(name, r.status_code, r.json())


def chat_script(name: str) -> list[Any]:
    """The tool calls the mock scenario implies (frontend/src/app/api/mock/chat), then an OpenUI answer.

    Evaluate runs the real evaluate flow (run_credit_analysis; the mock names calculate_score, same events).
    """
    from tests.infra.agent.fakes import answer, call, tools_turn

    turns: dict[str, list[Any]] = {
        "chat_progress": [tools_turn(call("get_application", application_id=1040))],
        "chat_evaluate": [
            tools_turn(
                call("get_application", application_id=1023), call("get_applicant_history", application_id=1023)
            ),
            tools_turn(call("run_credit_analysis", application_id=1023)),
        ],
        "chat_case_question": [
            tools_turn(call("get_assessment", application_id=1040), call("get_application", application_id=1040))
        ],
    }
    return [*turns[name], answer('root = Stack([t])\nt = TextContent("…")')]


@pytest.mark.parametrize("name", _pending(CHAT))
async def test_backend_chat_events(name: str, app: Any, seeded: Any) -> None:
    """Offline: the container's chat model is a scripted one; tools, specialists (no key → code fallback),
    services and the checkpointer run for real on the seeded DB."""
    from tests.infra.agent.fakes import ScriptedChatModel

    client, c = seeded, app.state.container
    fx = load(name)
    model = ScriptedChatModel(script=chat_script(name))
    events: list[dict[str, Any]] = []
    with c.chat_model.override(model):
        c.orchestrator.reset()
        try:
            async with client.stream("POST", "/api/chat", json=fx["request"]) as r:
                assert r.status_code == 200
                async for line in r.aiter_lines():
                    if line.startswith("data: "):
                        events.append(json.loads(line[6:]))
        finally:
            await c.orchestrator().aclose()
            c.orchestrator.reset()
    check_events(events)
    assert events[-1]["type"] == "done", events[-1]  # an `error` frame is valid SSE but not a passing turn
    assert [e["name"] for e in events if e["type"] == "tool"] == [
        n for turn in model.script for n in (tc["name"] for tc in turn.tool_calls)
    ]
    assert model.log["i"] == len(model.script)  # every scripted turn was used

    # At least the mock's side effects (get_application also streams the case progress; alerts depend on risk).
    assert {e["type"] for e in fx["events"]} - {"text"} <= {e["type"] for e in events}


async def test_chat_without_api_key_says_so(client: Any) -> None:
    """Tests run with LLM_API_KEY="": a clear Mongolian error frame, no httpx failure."""
    async with client.stream("POST", "/api/chat", json={"thread_id": "t", "message": "сайн уу"}) as r:
        assert r.status_code == 200
        events = [json.loads(line[6:]) async for line in r.aiter_lines() if line.startswith("data: ")]
    assert events == [{"type": "error", "message": "Чатын загвар тохируулагдаагүй байна (LLM_API_KEY)."}]
