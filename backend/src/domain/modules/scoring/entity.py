from dataclasses import dataclass
from typing import Literal

from src.domain.shared.codes import Decision, RiskLevel


@dataclass(kw_only=True, slots=True)
class ScoreFactor:
    label: str
    impact: Literal["positive", "negative"]
    detail: str | None = None


@dataclass(kw_only=True, slots=True)
class ScoreResult:
    """Deterministic output of the scoring model. Agents explain it; they never change it."""

    score: int
    risk_level: RiskLevel
    dti: float
    factors: list[ScoreFactor]
    recommendation: Decision


@dataclass(kw_only=True, slots=True)
class IncomeCheck:
    """Declared income against one verifying source."""

    key: Literal["statement", "khur"]
    label: str
    value: int | None  # None: the source shows no income
    short: bool  # below declared by more than INCOME_TOLERANCE
