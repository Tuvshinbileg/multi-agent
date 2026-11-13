from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Final

from src.domain.modules.application.exceptions import ApplicationNotFoundError
from src.domain.modules.case.entity import Alert, Assessment, AuditEntry, CaseProgress, DecisionRecord
from src.domain.modules.case.exceptions import AssessmentNotFoundError, ProgressNotFoundError
from src.domain.modules.case.service import CaseApplicant, DecisionOutcome, ICaseService
from src.domain.shared.codes import AlertAction, AlertSeverity, Decision, InfoSource, Status
from src.domain.shared.exceptions import ValidationError
from src.domain.shared.unit_of_work import IUnitOfWork

STATUS_AFTER: Final[dict[Decision, Status]] = {
    "approve": "approved",
    "reject": "rejected",
    "request_info": "info_requested",
}
REQUEST_INFO_NOTE: Final = "Нэмэлт мэдээлэл хүссэн"
REASON_REQUIRED: Final = "Шалтгаан заавал оруулна."  # mock cases/[id]/alerts
SEVERITY_RANK: Final[dict[AlertSeverity, int]] = {"info": 0, "warning": 1, "danger": 2}


def _content(a: Alert) -> tuple[object, ...]:
    """What a re-raise may change (source, raise order and resolution stay)."""
    return (a.severity, a.title, a.detail, list(a.evidence), a.focus, a.applicant_tab)


class CaseService(ICaseService):
    def __init__(
        self,
        uow: IUnitOfWork,
        today: Callable[[], date] = date.today,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._uow = uow
        self._today = today
        self._now = now

    @staticmethod
    async def _require_case(uow: IUnitOfWork, application_id: int) -> None:
        if await uow.applications.get(application_id) is None:
            raise ApplicationNotFoundError("not found")

    async def progress(self, application_id: int) -> CaseProgress:
        async with self._uow as uow:
            progress = await uow.progress.get(application_id)
        if progress is None:
            raise ProgressNotFoundError("not found")
        return progress

    async def alerts(self, application_id: int) -> list[Alert]:
        async with self._uow as uow:
            await self._require_case(uow, application_id)
            return await uow.alerts.list_for_case(application_id)

    async def raise_alerts(self, application_id: int, alerts: list[Alert]) -> list[Alert]:
        async with self._uow as uow:
            await self._require_case(uow, application_id)
            stored = {a.id: a for a in await uow.alerts.list_for_case(application_id)}
            latest = {a.id: a for a in alerts}  # a re-raise within one call: the last one wins
            added = await uow.alerts.add_many(application_id, [a for a in latest.values() if a.id not in stored])
            updated = [
                replace(a, resolution=stored[a.id].resolution)
                for a in latest.values()
                if a.id in stored and _content(a) != _content(stored[a.id])
            ]
            await uow.alerts.update_many(application_id, updated)
            now = self._now()
            if added:
                await uow.audit.add(
                    AuditEntry(
                        application_id=application_id,
                        action="alert.raised",
                        at=now,
                        data={"alert_ids": [a.id for a in added]},
                    )
                )
            if updated:
                escalated = [
                    a.id
                    for a in updated
                    if a.resolution is not None and SEVERITY_RANK[a.severity] > SEVERITY_RANK[stored[a.id].severity]
                ]
                await uow.audit.add(
                    AuditEntry(
                        application_id=application_id,
                        action="alert.updated",
                        at=now,
                        data={
                            "alert_ids": [a.id for a in updated],
                            "severity": {a.id: [stored[a.id].severity, a.severity] for a in updated},
                            # resolved earlier, now more severe: stays resolved, flagged for review
                            "escalated_resolved": escalated,
                        },
                    )
                )
            await uow.commit()
        changed = {a.id: a for a in [*added, *updated]}
        return [changed[i] for i in latest if i in changed]

    async def resolve_alert(self, application_id: int, alert: Alert, action: AlertAction, reason: str) -> Alert:
        if not reason.strip():
            raise ValidationError({"reason": REASON_REQUIRED})
        async with self._uow as uow:
            await self._require_case(uow, application_id)
            saved = next((a for a in await uow.alerts.list_for_case(application_id) if a.id == alert.id), None)
            if saved is None:  # e.g. an agent alert shown in chat but not stored yet
                await uow.alerts.add_many(application_id, [alert])
                saved = alert
            saved.resolve(action, reason, self._now())
            await uow.alerts.save_resolution(application_id, saved)
            await uow.audit.add(
                AuditEntry(
                    application_id=application_id,
                    action="alert.resolved",
                    at=self._now(),
                    data={"alert_id": saved.id, "source": saved.source, "action": action, "reason": reason.strip()},
                )
            )
            await uow.commit()
        return saved

    async def assessment(self, application_id: int) -> Assessment:
        async with self._uow as uow:
            assessment = await uow.assessments.latest(application_id)
        if assessment is None:
            raise AssessmentNotFoundError("not found")
        return assessment

    async def save_assessment(self, assessment: Assessment) -> Assessment:
        app_id = assessment.application_id
        async with self._uow as uow:
            await self._require_case(uow, app_id)
            statements = await uow.statements.list_for_case(app_id)
            alerts = await uow.alerts.list_for_case(app_id)
            info = await uow.info_pulls.latest_for_case(app_id)
            info_fetched: dict[InfoSource, str] = {src: r.fetched_at for src, r in info.items()}
            stamped = replace(
                assessment,
                statement_ids=[s.id for s in statements],
                alert_ids=[a.id for a in alerts],
                info_fetched=info_fetched,
                decision=None,
            )
            saved = await uow.assessments.save(stamped)
            await uow.audit.add(
                AuditEntry(
                    application_id=app_id,
                    action="assessment.saved",
                    at=self._now(),
                    data={"score": saved.score, "recommendation": saved.recommendation, "dti": saved.dti},
                )
            )
            await uow.commit()
        return saved

    async def applicant(self, application_id: int) -> CaseApplicant:
        async with self._uow as uow:
            application = await uow.applications.get(application_id)
            if application is None:
                raise ApplicationNotFoundError("not found")
            history = await uow.applications.list_for_applicant(application.applicant_id, exclude_id=application_id)
            info = await uow.info_pulls.latest_for_case(application_id)
        return CaseApplicant(application_id=application_id, history=history, info=info)

    async def record_decision(
        self, application_id: int, decision: Decision, comment: str | None = None
    ) -> DecisionOutcome:
        comment = (comment or "").strip() or None
        now = self._now()
        async with self._uow as uow:
            await self._require_case(uow, application_id)
            current = await uow.progress.get(application_id)
            if current is None:
                raise ProgressNotFoundError("not found")
            note = comment if decision == "reject" else REQUEST_INFO_NOTE if decision == "request_info" else None
            progress = current.after_decision(decision, self._today().isoformat(), note)  # ConflictError if decided
            await uow.progress.save(progress)
            await uow.applications.set_status(application_id, STATUS_AFTER[decision])
            assessment = await uow.assessments.latest(application_id)
            if assessment is not None:
                assessment.record_decision(DecisionRecord(decision=decision, at=now, comment=comment))
                await uow.assessments.update_decision(assessment)
            await uow.audit.add(
                AuditEntry(
                    application_id=application_id,
                    action="decision.recorded",
                    at=now,
                    data={"decision": decision, "comment": comment, "step": progress.current_step},
                )
            )
            await uow.commit()
        return DecisionOutcome(assessment=assessment, progress=progress)
