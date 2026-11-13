"""SSE events of POST /api/chat, in the order the frontend expects:
tool* → alert* → assessment? → progress? → focus? → text* → done | error."""

from dataclasses import dataclass

from src.domain.modules.case.entity import Alert, Assessment, CaseProgress
from src.domain.modules.statement.entity import DocFocus


@dataclass(frozen=True, slots=True)
class ToolEvent:
    name: str


@dataclass(frozen=True, slots=True)
class AlertEvent:
    alert: Alert


@dataclass(frozen=True, slots=True)
class AssessmentEvent:
    assessment: Assessment


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    progress: CaseProgress


@dataclass(frozen=True, slots=True)
class FocusEvent:
    focus: DocFocus


@dataclass(frozen=True, slots=True)
class TextEvent:
    delta: str


@dataclass(frozen=True, slots=True)
class DoneEvent:
    pass


@dataclass(frozen=True, slots=True)
class ErrorEvent:
    message: str


ChatEvent = ToolEvent | AlertEvent | AssessmentEvent | ProgressEvent | FocusEvent | TextEvent | DoneEvent | ErrorEvent
