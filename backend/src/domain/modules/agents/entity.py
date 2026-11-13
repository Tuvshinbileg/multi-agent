"""Structured outputs of the specialist agents (docs/agent-design.md §4)."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from src.domain.modules.case.entity import Alert
from src.domain.modules.scoring.entity import ScoreFactor
from src.domain.modules.statement.entity import DocFocus
from src.domain.shared.codes import AdviceKind, Decision, Tone


@dataclass(kw_only=True, slots=True)
class Evidence:
    source: Literal["application", "zms", "khur", "statement", "score_model"]
    ref: str  # "ЗМС 2026-11-05 14:15", "Хаан банк 2026-05-01 – 2026-10-31", "DTI дүрэм"
    focus: DocFocus | None = None


@dataclass(kw_only=True, slots=True)
class CreditAnalysis:
    recommendation: Decision
    factors: list[ScoreFactor]  # from calculate_score; the agent must not invent any
    summary: str
    evidence: list[Evidence] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)


@dataclass(kw_only=True, slots=True)
class EvidenceFindings:
    kind: AdviceKind
    findings: list[str]
    checks: list[str]
    alerts: list[Alert] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)


@dataclass(kw_only=True, slots=True)
class ClarificationDraft:
    questions: list[str]
    message_draft: str


@dataclass(kw_only=True, slots=True)
class PolicyCheck:
    status: Literal["pass", "warn", "fail"]
    reasons: list[str] = field(default_factory=list)


@dataclass(kw_only=True, slots=True)
class AdvicePoint:
    label: str
    detail: str
    tone: Tone


@dataclass(kw_only=True, slots=True)
class Advice:
    """Response of POST /api/advice (AdvicePanel)."""

    verdict: Literal["positive", "caution", "negative"]
    headline: str
    summary: str
    points: list[AdvicePoint]
    recommendations: list[str]
    generated_at: datetime


@dataclass(kw_only=True, slots=True)
class AdviceRequest:
    kind: AdviceKind
    data: object  # already-fetched result, name removed, register masked
    subject: str | None = None
    application_id: int | None = None
