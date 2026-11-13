from typing import Any, get_args

from pydantic import field_validator

from src.api.schemas.base import Schema
from src.api.schemas.common import ToneItem
from src.domain.shared.codes import InfoSource


def _known_source(v: Any) -> Any:
    """An empty or unknown source reads as "not chosen", so the router answers the mock's Mongolian message."""
    return v if v in get_args(InfoSource) else None


class InfoFetchRequest(Schema):
    source: InfoSource | None = None
    register_no: str
    application_id: int | None = None

    _source = field_validator("source", mode="before")(_known_source)


class CaseInfoRequest(Schema):
    source: InfoSource | None = None

    _source = field_validator("source", mode="before")(_known_source)


class InfoSubjectDTO(Schema):
    full_name: str
    register_masked: str


class InfoSectionDTO(Schema):
    title: str
    columns: list[str]
    rows: list[list[str]]
    empty: str | None = None


class InfoFetchResponse(Schema):
    source: InfoSource
    fetched_at: str
    subject: InfoSubjectDTO
    summary: list[ToneItem]
    sections: list[InfoSectionDTO]
    income: int | None = None
    application_id: int | None = None
