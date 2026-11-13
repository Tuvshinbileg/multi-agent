from dataclasses import dataclass, field
from datetime import datetime

from src.domain.modules.scoring.entity import ScoreFactor
from src.domain.modules.statement.entity import DocFocus
from src.domain.shared.codes import (
    LOAN_STEP_CODES,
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
from src.domain.shared.exceptions import ConflictError, ValidationError


@dataclass(kw_only=True, slots=True)
class ProgressEvent:
    step: LoanStep
    date: str | None = None
    note: str | None = None


@dataclass(kw_only=True, slots=True)
class CaseProgress:
    application_id: int
    current_step: LoanStep
    state: StepState
    events: list[ProgressEvent] = field(default_factory=list)

    @property
    def decided(self) -> bool:
        return self.state == "rejected" or LOAN_STEP_CODES.index(self.current_step) > LOAN_STEP_CODES.index("decision")

    def after_decision(self, decision: Decision, on: str, note: str | None = None) -> "CaseProgress":
        """approve → contract (active) · reject → decision (rejected) · request_info → analysis (waiting)."""
        if self.decided:
            raise ConflictError("Шийдвэр аль хэдийн гарсан байна.")
        step: LoanStep
        state: StepState
        if decision == "approve":
            step, state = "contract", "active"
        elif decision == "reject":
            step, state = "decision", "rejected"
        else:
            step, state = "analysis", "waiting"
        upto = LOAN_STEP_CODES.index(step)
        kept = [e for e in self.events if LOAN_STEP_CODES.index(e.step) < upto]
        done = {e.step for e in kept}
        filled = kept + [ProgressEvent(step=s, date=on) for s in LOAN_STEP_CODES[:upto] if s not in done]
        filled.sort(key=lambda e: LOAN_STEP_CODES.index(e.step))
        return CaseProgress(
            application_id=self.application_id,
            current_step=step,
            state=state,
            events=[*filled, ProgressEvent(step=step, date=on, note=note)],
        )


@dataclass(kw_only=True, slots=True)
class AlertResolution:
    action: AlertAction
    reason: str
    at: datetime


@dataclass(kw_only=True, slots=True)
class Alert:
    """A risk signal on a case (SmartAlert + TrackedAlert.resolution)."""

    id: str  # stable per signal, e.g. "rule-overdue-1040"
    severity: AlertSeverity
    title: str
    source: AlertSource
    detail: str | None = None
    evidence: list[str] = field(default_factory=list)
    focus: DocFocus | None = None
    applicant_tab: ApplicantTab | None = None
    resolution: AlertResolution | None = None

    def resolve(self, action: AlertAction, reason: str, at: datetime) -> None:
        if not reason.strip():
            raise ValidationError({"reason": "Шалтгаан заавал оруулна."})  # same text as the mock
        self.resolution = AlertResolution(action=action, reason=reason.strip(), at=at)


@dataclass(kw_only=True, slots=True)
class DecisionRecord:
    decision: Decision
    at: datetime
    comment: str | None = None
    officer: str | None = None  # identity once auth exists (Phase 3)


@dataclass(kw_only=True, slots=True)
class Assessment:
    """The AI's latest evaluation of a case (CaseAssessment) and what it was based on."""

    application_id: int
    recommendation: Decision
    score: int
    risk_level: RiskLevel
    dti: float
    factors: list[ScoreFactor]
    summary: str
    generated_at: datetime
    statement_ids: list[str] | None = None
    alert_ids: list[str] | None = None
    info_fetched: dict[InfoSource, str] | None = None
    decision: DecisionRecord | None = None

    def record_decision(self, record: DecisionRecord) -> None:
        """A final decision is recorded once; asking for more info (request_info) isn't final and is replaced."""
        if self.decision is not None and self.decision.decision != "request_info":
            raise ConflictError("Шийдвэр аль хэдийн бүртгэгдсэн байна.")
        self.decision = record


@dataclass(kw_only=True, slots=True)
class AuditEntry:
    """Who did what to a case. Never holds a full register number."""

    application_id: int | None
    action: str  # "decision.recorded", "alert.resolved", "info.fetched", "statement.analyzed", ...
    at: datetime
    actor: str = "officer"
    data: dict[str, object] = field(default_factory=dict)
