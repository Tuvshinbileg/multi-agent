"""Case records: progress, alerts (+ resolutions), assessments (+ decision), ЗМС/ХУР pulls, audit log."""

from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.domain.modules.case.entity import (
    Alert,
    AlertResolution,
    Assessment,
    AuditEntry,
    CaseProgress,
    DecisionRecord,
    ProgressEvent,
)
from src.domain.modules.case.exceptions import AssessmentNotFoundError
from src.domain.modules.case.repository import (
    IAlertRepository,
    IAssessmentRepository,
    IAuditLogRepository,
    IInfoPullRepository,
    IProgressRepository,
)
from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.scoring.entity import ScoreFactor
from src.domain.modules.statement.entity import DocFocus
from src.domain.shared.codes import (
    AlertAction,
    AlertSeverity,
    AlertSource,
    ApplicantTab,
    Decision,
    InfoSource,
    LoanStep,
    RiskLevel,
    StepState,
)
from src.infra.database.alchemist.models import (
    AlertModel,
    AlertResolutionModel,
    AssessmentModel,
    AuditLogModel,
    CaseProgressEventModel,
    CaseProgressModel,
    DecisionModel,
    InfoPullModel,
)


def utc(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; everything we store is UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _drop_none(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


# --- progress ---------------------------------------------------------------------------------------------------


class ProgressRepository(IProgressRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def get(self, application_id: int) -> CaseProgress | None:
        m = await self._session.scalar(
            select(CaseProgressModel)
            .where(CaseProgressModel.application_id == application_id)
            .options(selectinload(CaseProgressModel.events))
            .execution_options(populate_existing=True)
        )
        if m is None:
            return None
        return CaseProgress(
            application_id=m.application_id,
            current_step=cast(LoanStep, m.current_step),
            state=cast(StepState, m.state),
            events=[ProgressEvent(step=cast(LoanStep, e.step), date=e.date, note=e.note) for e in m.events],
        )

    async def save(self, progress: CaseProgress) -> None:
        m = await self._session.get(CaseProgressModel, progress.application_id)
        if m is None:
            self._session.add(
                CaseProgressModel(
                    application_id=progress.application_id, current_step=progress.current_step, state=progress.state
                )
            )
        else:
            m.current_step = progress.current_step
            m.state = progress.state
        await self._session.execute(
            delete(CaseProgressEventModel).where(CaseProgressEventModel.application_id == progress.application_id)
        )
        await self._session.flush()
        self._session.add_all(
            CaseProgressEventModel(
                application_id=progress.application_id, position=i, step=e.step, date=e.date, note=e.note
            )
            for i, e in enumerate(progress.events)
        )
        await self._session.flush()


# --- alerts -----------------------------------------------------------------------------------------------------


def _to_alert(m: AlertModel, resolution: AlertResolutionModel | None) -> Alert:
    return Alert(
        id=m.id,
        severity=cast(AlertSeverity, m.severity),
        title=m.title,
        source=cast(AlertSource, m.source),
        detail=m.detail,
        evidence=list(m.evidence or []),
        focus=DocFocus(**m.focus) if m.focus else None,
        applicant_tab=cast(ApplicantTab | None, m.applicant_tab),
        resolution=AlertResolution(
            action=cast(AlertAction, resolution.action), reason=resolution.reason, at=utc(resolution.at)
        )
        if resolution
        else None,
    )


class AlertRepository(IAlertRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def list_for_case(self, application_id: int) -> list[Alert]:
        alerts = (
            await self._session.scalars(
                select(AlertModel)
                .where(AlertModel.application_id == application_id)
                .order_by(AlertModel.created_at, AlertModel.id)
            )
        ).all()
        resolutions = (
            await self._session.scalars(
                select(AlertResolutionModel)
                .where(AlertResolutionModel.application_id == application_id)
                .order_by(AlertResolutionModel.id)
            )
        ).all()
        latest = {r.alert_id: r for r in resolutions}  # append-only: the last row wins
        return [_to_alert(a, latest.get(a.id)) for a in alerts]

    async def add_many(self, application_id: int, alerts: list[Alert]) -> list[Alert]:
        known = set(
            (
                await self._session.scalars(select(AlertModel.id).where(AlertModel.application_id == application_id))
            ).all()
        )
        added: list[Alert] = []
        now = datetime.now(UTC)
        for alert in alerts:
            if alert.id in known:
                continue
            known.add(alert.id)
            self._session.add(
                AlertModel(
                    application_id=application_id,
                    id=alert.id,
                    severity=alert.severity,
                    title=alert.title,
                    source=alert.source,
                    detail=alert.detail,
                    evidence=list(alert.evidence),
                    focus=_drop_none(asdict(alert.focus)) if alert.focus else None,
                    applicant_tab=alert.applicant_tab,
                    # Explicit, strictly increasing: list order is the order alerts were raised.
                    created_at=now + timedelta(microseconds=len(added)),
                )
            )
            added.append(alert)
        await self._session.flush()
        return added

    async def update_many(self, application_id: int, alerts: list[Alert]) -> None:
        if not alerts:
            return
        by_id = {a.id: a for a in alerts}  # last one wins
        rows = (
            await self._session.scalars(
                select(AlertModel).where(AlertModel.application_id == application_id, AlertModel.id.in_(list(by_id)))
            )
        ).all()
        for m in rows:
            alert = by_id[m.id]
            m.severity = alert.severity
            m.title = alert.title
            m.detail = alert.detail
            m.evidence = list(alert.evidence)
            m.focus = _drop_none(asdict(alert.focus)) if alert.focus else None
            m.applicant_tab = alert.applicant_tab
        await self._session.flush()

    async def save_resolution(self, application_id: int, alert: Alert) -> None:
        if alert.resolution is None:
            return
        self._session.add(
            AlertResolutionModel(
                application_id=application_id,
                alert_id=alert.id,
                action=alert.resolution.action,
                reason=alert.resolution.reason,
                at=alert.resolution.at,
            )
        )
        await self._session.flush()


# --- assessments ------------------------------------------------------------------------------------------------


def _to_assessment(m: AssessmentModel, d: DecisionModel | None) -> Assessment:
    return Assessment(
        application_id=m.application_id,
        recommendation=cast(Decision, m.recommendation),
        score=m.score,
        risk_level=cast(RiskLevel, m.risk_level),
        dti=m.dti,
        factors=[ScoreFactor(**f) for f in m.factors],
        summary=m.summary,
        generated_at=utc(m.generated_at),
        statement_ids=m.statement_ids,
        alert_ids=m.alert_ids,
        info_fetched=cast(dict[InfoSource, str] | None, m.info_fetched),
        decision=DecisionRecord(decision=cast(Decision, d.decision), at=utc(d.at), comment=d.comment, officer=d.officer)
        if d
        else None,
    )


class AssessmentRepository(IAssessmentRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def _latest_row(self, application_id: int) -> AssessmentModel | None:
        return await self._session.scalar(
            select(AssessmentModel)
            .where(AssessmentModel.application_id == application_id)
            .order_by(AssessmentModel.generated_at.desc(), AssessmentModel.id.desc())
            .limit(1)
        )

    async def latest(self, application_id: int) -> Assessment | None:
        m = await self._latest_row(application_id)
        if m is None:
            return None
        # A new evaluation supersedes the one a decision was made on (same as the mock).
        d = await self._session.scalar(
            select(DecisionModel).where(
                DecisionModel.application_id == application_id, DecisionModel.assessment_id == m.id
            )
        )
        return _to_assessment(m, d)

    async def save(self, assessment: Assessment) -> Assessment:
        m = AssessmentModel(
            application_id=assessment.application_id,
            recommendation=assessment.recommendation,
            score=assessment.score,
            risk_level=assessment.risk_level,
            dti=assessment.dti,
            factors=[_drop_none(asdict(f)) for f in assessment.factors],
            summary=assessment.summary,
            generated_at=assessment.generated_at,
            statement_ids=assessment.statement_ids,
            alert_ids=assessment.alert_ids,
            info_fetched=dict(assessment.info_fetched) if assessment.info_fetched is not None else None,
        )
        self._session.add(m)
        await self._session.flush()
        return replace(assessment, decision=None)

    async def update_decision(self, assessment: Assessment) -> None:
        if assessment.decision is None:
            return
        row = await self._latest_row(assessment.application_id)
        if row is None:
            raise AssessmentNotFoundError("not found")
        rec = assessment.decision
        d = await self._session.scalar(
            select(DecisionModel).where(DecisionModel.application_id == assessment.application_id)
        )
        if d is None:
            d = DecisionModel(application_id=assessment.application_id)
            self._session.add(d)
        d.assessment_id = row.id
        d.decision = rec.decision
        d.comment = rec.comment
        d.officer = rec.officer
        d.at = rec.at
        await self._session.flush()


# --- ЗМС / ХУР pulls --------------------------------------------------------------------------------------------


def info_from_payload(p: dict[str, Any]) -> InfoFetchResult:
    return InfoFetchResult(
        source=cast(InfoSource, p["source"]),
        fetched_at=p["fetched_at"],
        subject=InfoSubject(**p["subject"]),
        summary=[InfoSummaryItem(**s) for s in p.get("summary", [])],
        sections=[InfoSection(**s) for s in p.get("sections", [])],
        income=p.get("income"),
        application_id=p.get("application_id"),
    )


class InfoPullRepository(IInfoPullRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def latest_for_case(self, application_id: int) -> dict[InfoSource, InfoFetchResult]:
        rows = (
            await self._session.scalars(
                select(InfoPullModel).where(InfoPullModel.application_id == application_id).order_by(InfoPullModel.id)
            )
        ).all()
        out: dict[InfoSource, InfoFetchResult] = {}
        for r in rows:  # later pulls replace earlier ones
            out[cast(InfoSource, r.source)] = info_from_payload(r.payload)
        return out

    async def save(self, application_id: int, result: InfoFetchResult) -> None:
        payload = asdict(replace(result, application_id=application_id))
        self._session.add(
            InfoPullModel(
                application_id=application_id, source=result.source, fetched_at=result.fetched_at, payload=payload
            )
        )
        await self._session.flush()


# --- audit ------------------------------------------------------------------------------------------------------


class AuditLogRepository(IAuditLogRepository):
    def __init__(self, session: AsyncSession):
        self._session = session

    async def add(self, entry: AuditEntry) -> None:
        self._session.add(
            AuditLogModel(
                application_id=entry.application_id,
                action=entry.action,
                actor=entry.actor,
                at=entry.at,
                data=dict(entry.data),
            )
        )
        await self._session.flush()
