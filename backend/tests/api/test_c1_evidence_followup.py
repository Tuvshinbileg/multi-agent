"""Background Evidence Analyst after a ЗМС/ХУР pull or a statement on a case: the real app, services and seeded DB;
only the light model is scripted. The response is unchanged; the alerts land on the case after it is sent."""

import logging
from typing import Any

import pytest
from dependency_injector import providers

from tests.api.test_a3_statements import statement_pdf
from tests.infra.agent.specialists.conftest import RecordingModel, structured


def overdue_alert(severity: str) -> Any:
    return structured(
        findings=["ЗМС-д хугацаа хэтэрсэн зээл бүртгэлтэй."],
        checks=["Хугацаа хэтрэлтийн шалтгааныг тодруулах"],
        alerts=[{"severity": severity, "title": "Хугацаа хэтэрсэн зээлтэй"}],
    )


@pytest.fixture
def logs(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> pytest.LogCaptureFixture:
    # Alembic's fileConfig (migrated_url) disables loggers that already exist, ours included.
    monkeypatch.setattr(logging.getLogger("los.agent"), "disabled", False)
    caplog.set_level(logging.INFO, logger="los.agent")
    return caplog


@pytest.fixture
async def api(app: Any, client: Any) -> Any:
    from scripts.seed import seed

    c = app.state.container
    await seed(c.database(), c.register_cipher(), c.scoring_service())
    return client


def use_model(app: Any, *answers: Any) -> RecordingModel:
    model = RecordingModel(script=list(answers))
    app.state.container.light_model.override(providers.Object(model))
    return model


async def agent_alerts(api: Any, application_id: int) -> list[dict[str, Any]]:
    r = await api.get(f"/api/cases/{application_id}/alerts")
    return [a for a in r.json() if a["source"] == "agent"]


async def test_case_info_pull_raises_the_analysts_alerts(app: Any, api: Any) -> None:
    model = use_model(app, overdue_alert("warning"))
    r = await api.post("/api/cases/1040/info", json={"source": "zms"})
    assert r.status_code == 200 and r.json()["source"] == "zms"
    (alert,) = await agent_alerts(api, 1040)
    assert alert["id"].startswith("agent-zms-1040-") and alert["severity"] == "warning"
    assert alert["applicant_tab"] == "zms"
    assert "СХ93042863" not in model.sent_text()  # the full register never reaches the model

    # A later pull re-raises the same signal (same stable id) with new content: the stored alert is refreshed.
    use_model(app, overdue_alert("danger"))
    assert (await api.post("/api/cases/1040/info", json={"source": "zms"})).status_code == 200
    (again,) = await agent_alerts(api, 1040)
    assert (again["id"], again["severity"]) == (alert["id"], "danger")


async def test_without_a_model_the_follow_up_still_runs(api: Any, logs: pytest.LogCaptureFixture) -> None:
    """No LLM key in tests: the analyst falls back to code texts (no alerts) and nothing fails."""
    r = await api.post("/api/cases/1040/info", json={"source": "khur"})
    assert r.status_code == 200
    assert "evidence follow-up kind=khur application_id=1040 alerts=0" in logs.text
    assert "failed" not in logs.text
    assert await agent_alerts(api, 1040) == []


async def test_info_fetch_follows_up_only_when_saved(app: Any, api: Any) -> None:
    use_model(app, overdue_alert("warning"))
    other = {"source": "zms", "register_no": "УЕ90120991", "application_id": 1040}  # someone else's register
    assert (await api.post("/api/info/fetch", json=other)).status_code == 200
    assert await agent_alerts(api, 1040) == []
    own = {**other, "register_no": "СХ93042863"}
    assert (await api.post("/api/info/fetch", json=own)).json()["application_id"] == 1040
    assert len(await agent_alerts(api, 1040)) == 1


async def test_statement_on_a_case_is_followed_up(app: Any, api: Any) -> None:
    use_model(
        app,
        structured(
            findings=["Орлого тогтвортой."],
            checks=[],
            alerts=[{"severity": "info", "title": "Цалингийн бус орлого их", "focus_direction": "in"}],
        ),
    )
    files = {"file": ("khan.pdf", statement_pdf(), "application/pdf")}
    r = await api.post("/api/statements/analyze", data={"bank": "khan", "application_id": "1036"}, files=files)
    assert r.status_code == 200 and r.json()["application_id"] == 1036
    (alert,) = await agent_alerts(api, 1036)
    assert alert["id"].startswith("agent-statement-1036-") and alert["focus"]["doc"] == r.json()["id"]


async def test_a_failing_follow_up_never_affects_the_request(
    app: Any, api: Any, logs: pytest.LogCaptureFixture
) -> None:
    class Boom(RuntimeError):
        pass

    def broken() -> Any:
        raise Boom("СХ93042863")  # a message that must not reach the log

    app.state.container.evidence_analyst.override(providers.Callable(broken))
    try:
        r = await api.post("/api/cases/1040/info", json={"source": "zms"})
    finally:
        app.state.container.evidence_analyst.reset_override()
    assert r.status_code == 200
    assert "evidence follow-up failed kind=zms application_id=1040: Boom" in logs.text
    assert "СХ93042863" not in logs.text
