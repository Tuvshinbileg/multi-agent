from typing import Literal

from src.api.schemas.application import ApplicationRow
from src.api.schemas.base import Schema
from src.api.schemas.common import SmartAlertDTO
from src.api.schemas.info import InfoFetchResponse
from src.domain.shared.codes import AlertSource, Decision, InfoSource, LoanStep, RiskLevel, StepState


class ScoreFactorDTO(Schema):
    label: str
    impact: Literal["positive", "negative"]
    detail: str | None = None


class DecisionDTO(Schema):
    decision: Decision
    comment: str | None = None
    at: str


class CaseAssessmentResponse(Schema):
    application_id: int
    recommendation: Decision
    score: int
    risk_level: RiskLevel
    dti: float
    factors: list[ScoreFactorDTO]
    summary: str
    generated_at: str
    statement_ids: list[str] | None = None
    alert_ids: list[str] | None = None
    info_fetched: dict[InfoSource, str] | None = None
    decision: DecisionDTO | None = None


class ProgressEventDTO(Schema):
    step: LoanStep
    date: str | None = None
    note: str | None = None


class CaseProgressResponse(Schema):
    application_id: int
    current_step: LoanStep
    state: StepState
    events: list[ProgressEventDTO]


class CaseApplicantResponse(Schema):
    application_id: int
    history: list[ApplicationRow]
    info: dict[InfoSource, InfoFetchResponse]


class AlertResolveRequest(Schema):
    """POST /api/cases/{id}/alerts: the alert travels with the resolution (it may be an unsaved agent alert)."""

    alert_id: str
    source: AlertSource
    title: str
    action: Literal["acknowledged", "dismissed"]
    reason: str
    at: str


class AlertResolveResponse(Schema):
    ok: bool


__all__ = ["SmartAlertDTO"]
