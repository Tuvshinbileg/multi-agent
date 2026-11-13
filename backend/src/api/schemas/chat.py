from typing import Annotated, Literal

from pydantic import Field

from src.api.schemas.base import Schema
from src.api.schemas.case import CaseAssessmentResponse, CaseProgressResponse
from src.api.schemas.common import DocFocusDTO, SmartAlertDTO


class ChatRequest(Schema):
    thread_id: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=20_000)


class ToolEventDTO(Schema):
    type: Literal["tool"]
    name: str


class AlertEventDTO(Schema):
    type: Literal["alert"]
    alert: SmartAlertDTO


class AssessmentEventDTO(Schema):
    type: Literal["assessment"]
    assessment: CaseAssessmentResponse


class ProgressEventDTO(Schema):
    type: Literal["progress"]
    progress: CaseProgressResponse


class FocusEventDTO(Schema):
    type: Literal["focus"]
    focus: DocFocusDTO


class TextEventDTO(Schema):
    type: Literal["text"]
    delta: str


class DoneEventDTO(Schema):
    type: Literal["done"]


class ErrorEventDTO(Schema):
    type: Literal["error"]
    message: str


ChatEventDTO = Annotated[
    ToolEventDTO
    | AlertEventDTO
    | AssessmentEventDTO
    | ProgressEventDTO
    | FocusEventDTO
    | TextEventDTO
    | DoneEventDTO
    | ErrorEventDTO,
    Field(discriminator="type"),
]
