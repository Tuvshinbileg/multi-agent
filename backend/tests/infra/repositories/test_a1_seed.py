"""scripts/seed.py reproduces the frontend demo (lib/mock/data.ts + progress/alerts/assessments) and is idempotent."""

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from scripts.seed import APPLICATIONS, seed
from src.domain.modules.application.entity import ApplicationFilter
from src.infra.database.alchemist.models import ApplicantModel, ApplicationModel
from src.infra.database.alchemist.session import Database
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.security.register_cipher import FernetRegisterCipher

FIXTURES = Path(__file__).parents[2] / "contract" / "fixtures"


def body(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["body"]


async def test_seed_is_idempotent(database: Database, cipher: FernetRegisterCipher) -> None:
    first = await seed(database, cipher)
    assert (first.applicants, first.applications, first.assessments) == (8, 9, 3)
    assert first.alerts > 0
    again = await seed(database, cipher)
    assert (again.applicants, again.applications, again.alerts, again.assessments) == (0, 0, 0, 0)


async def test_seed_matches_demo(database: Database, cipher: FernetRegisterCipher, uow: SqlAlchemyUnitOfWork) -> None:
    await seed(database, cipher)
    async with uow:
        rows = await uow.applications.search(ApplicationFilter())
        assert {r.id for r in rows} == {a.id for a in APPLICATIONS}
        assert rows[0].id == 1047 and rows[-1].id == 958  # newest first

        p = await uow.progress.get(1040)
        assert p is not None
        expected = body("case_progress_200")
        assert (p.current_step, p.state) == (expected["current_step"], expected["state"])
        assert [(e.step, e.date, e.note) for e in p.events] == [
            (e["step"], e.get("date"), e.get("note")) for e in expected["events"]
        ]

        alerts = await uow.alerts.list_for_case(1040)
        fx = body("case_alerts_get_200")[0]
        overdue = next(a for a in alerts if a.id == fx["id"])
        assert (overdue.severity, overdue.title, overdue.detail, overdue.evidence, overdue.applicant_tab) == (
            fx["severity"],
            fx["title"],
            fx["detail"],
            fx["evidence"],
            fx["applicant_tab"],
        )

        a = await uow.assessments.latest(1018)
        fx = body("case_assessment_200")
        assert a is not None and a.decision is not None
        assert (a.score, a.dti, a.risk_level, a.recommendation, a.summary) == (
            fx["score"],
            fx["dti"],
            fx["risk_level"],
            fx["recommendation"],
            fx["summary"],
        )
        assert [(f.label, f.impact, f.detail) for f in a.factors] == [
            (f["label"], f["impact"], f.get("detail")) for f in fx["factors"]
        ]
        assert a.generated_at.isoformat().startswith("2026-10-16T02:15")
        assert a.decision.decision == "approve" and a.decision.at.isoformat().startswith("2026-10-17T03:40")
        assert await uow.assessments.latest(1036) is None

        history = await uow.applications.list_for_applicant(rows[0].applicant_id)
        assert [h.id for h in history] == [1047]
        same_person = next(r for r in rows if r.id == 1023)
        assert [h.id for h in await uow.applications.list_for_applicant(same_person.applicant_id)] == [1023, 958]

        paid = await uow.session.scalar(select(ApplicationModel.disbursed_at).where(ApplicationModel.id == 958))
        assert paid is not None and paid.isoformat() == "2025-11-13"

        # No register number in clear anywhere in the applicants table.
        dump = " ".join(
            f"{m.register_token} {m.register_hash} {m.register_masked}"
            for m in (await uow.session.scalars(select(ApplicantModel))).all()
        )
        assert all(f.register_no not in dump for f in APPLICATIONS)
