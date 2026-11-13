"""Re-raising an alert with a stable id refreshes its content and keeps its resolution (CaseService + SQLAlchemy
repository on the seeded SQLite demo)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select

from scripts.seed import seed
from src.domain.modules.case.entity import Alert
from src.domain.modules.statement.entity import DocFocus
from src.infra.database.alchemist.models import AuditLogModel
from src.infra.database.alchemist.session import Database
from src.infra.services.case_service import CaseService
from tests.infra.repositories.a1_support import make_cipher, make_uow, open_database

NOW = datetime(2026, 11, 6, 3, 0, tzinfo=UTC)
CASE = 1036


@pytest.fixture
async def db(migrated_url: str) -> AsyncIterator[Database]:
    async with open_database(migrated_url) as d:
        await seed(d, make_cipher())
        yield d


@pytest.fixture
def cases(db: Database) -> CaseService:
    return CaseService(make_uow(db), now=lambda: NOW)


def score_alert(severity: Any = "warning", title: str = "Скор дунд эрсдэлтэй: 610", **kw: Any) -> Alert:
    return Alert(id=f"agent-score-{CASE}", severity=severity, title=title, source="agent", **kw)


async def stored(cases: CaseService, alert_id: str) -> Alert:
    return next(a for a in await cases.alerts(CASE) if a.id == alert_id)


async def audit(db: Database, action: str) -> list[dict[str, Any]]:
    async with db.session_factory() as s:
        rows = (await s.scalars(select(AuditLogModel).where(AuditLogModel.action == action))).all()
        return [r.data for r in rows if r.application_id == CASE]


async def test_re_raise_updates_content_in_place(cases: CaseService, db: Database) -> None:
    before = [a.id for a in await cases.alerts(CASE)]
    assert await cases.raise_alerts(CASE, [score_alert()]) == [score_alert()]

    new = score_alert(
        "danger",
        "Скор өндөр эрсдэлтэй: 540",
        detail="Шинэ ЗМС-ийн дагуу",
        evidence=["Хугацаа хэтрэлт: 1"],
        focus=DocFocus(label="ЗМС", doc="zms"),
        applicant_tab="zms",
    )
    assert await cases.raise_alerts(CASE, [new]) == [new]
    got = await stored(cases, new.id)
    assert (got.severity, got.title, got.detail, got.evidence) == new_fields(new)
    assert got.focus == new.focus and got.applicant_tab == "zms" and got.source == "agent"
    assert [a.id for a in await cases.alerts(CASE)] == [*before, new.id]  # same place, no duplicate

    assert await cases.raise_alerts(CASE, [new]) == []  # unchanged: nothing to emit or audit
    (entry,) = await audit(db, "alert.updated")
    assert entry["alert_ids"] == [new.id] and entry["severity"] == {new.id: ["warning", "danger"]}
    assert entry["escalated_resolved"] == []


def new_fields(a: Alert) -> tuple[Any, ...]:
    return (a.severity, a.title, a.detail, a.evidence)


async def test_resolved_alert_stays_resolved_and_escalation_is_audited(cases: CaseService, db: Database) -> None:
    await cases.raise_alerts(CASE, [score_alert()])
    await cases.resolve_alert(CASE, score_alert(), "acknowledged", "Тайлбар авсан")

    (updated,) = await cases.raise_alerts(CASE, [score_alert("danger", "Скор өндөр эрсдэлтэй: 540")])
    assert updated.resolution is not None and updated.resolution.reason == "Тайлбар авсан"  # what the tool emits
    got = await stored(cases, updated.id)
    assert got.severity == "danger" and got.resolution is not None and got.resolution.action == "acknowledged"
    (entry,) = await audit(db, "alert.updated")
    assert entry["escalated_resolved"] == [updated.id]

    # A milder re-raise of a resolved alert is not an escalation.
    await cases.raise_alerts(CASE, [score_alert("info", "Скор хэвийн")])
    assert [e["escalated_resolved"] for e in await audit(db, "alert.updated")] == [[updated.id], []]


async def test_mixed_batch_returns_added_and_updated_in_input_order(cases: CaseService) -> None:
    await cases.raise_alerts(CASE, [score_alert()])
    other = Alert(id=f"agent-policy-{CASE}", severity="warning", title="Бодлого", source="agent")
    changed = score_alert("danger")
    # duplicates within one call: the last one wins
    assert await cases.raise_alerts(CASE, [other, score_alert(), changed]) == [other, changed]
    assert (await stored(cases, changed.id)).severity == "danger"
