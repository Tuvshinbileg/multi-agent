from typing import Literal

from src.api.schemas.base import Schema
from src.domain.shared.codes import AlertSeverity, AlertSource, ApplicantTab, Tone


class DocFocusDTO(Schema):
    label: str
    doc: str | None = None
    ids: list[str] | None = None
    direction: Literal["in", "out"] | None = None
    categories: list[str] | None = None


class AlertResolutionDTO(Schema):
    action: Literal["acknowledged", "dismissed"]
    reason: str
    at: str


class SmartAlertDTO(Schema):
    id: str
    severity: AlertSeverity
    title: str
    detail: str | None = None
    evidence: list[str] | None = None
    source: AlertSource
    focus: DocFocusDTO | None = None
    applicant_tab: ApplicantTab | None = None


class TrackedAlertDTO(SmartAlertDTO):
    resolution: AlertResolutionDTO | None = None


class ToneItem(Schema):
    label: str
    value: str
    tone: Tone | None = None
