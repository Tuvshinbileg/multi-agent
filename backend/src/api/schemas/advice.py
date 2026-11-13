from typing import Any, Literal

from src.api.schemas.base import Schema
from src.domain.shared.codes import AdviceKind, Tone


class AdviceRequestDTO(Schema):
    kind: AdviceKind
    subject: str | None = None
    application_id: int | None = None
    data: Any


class AdvicePointDTO(Schema):
    label: str
    detail: str
    tone: Tone


class AdviceResponse(Schema):
    verdict: Literal["positive", "caution", "negative"]
    headline: str
    summary: str
    points: list[AdvicePointDTO]
    recommendations: list[str]
    generated_at: str
