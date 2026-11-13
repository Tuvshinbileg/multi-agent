from dataclasses import dataclass, field

from src.domain.shared.codes import InfoSource, Tone


@dataclass(kw_only=True, slots=True)
class InfoSubject:
    full_name: str
    register_masked: str


@dataclass(kw_only=True, slots=True)
class InfoSummaryItem:
    label: str
    value: str
    tone: Tone | None = None


@dataclass(kw_only=True, slots=True)
class InfoSection:
    title: str
    columns: list[str]
    rows: list[list[str]]
    empty: str | None = None


@dataclass(kw_only=True, slots=True)
class InfoFetchResult:
    """Source-agnostic pull (ЗМС, ХУР, ...): key facts in summary, record lists in sections."""

    source: InfoSource
    fetched_at: str
    subject: InfoSubject
    summary: list[InfoSummaryItem] = field(default_factory=list)
    sections: list[InfoSection] = field(default_factory=list)
    income: int | None = None  # ХУР: monthly income confirmed by social insurance / pension
    application_id: int | None = None

    def section_rows(self, title: str) -> list[list[str]]:
        return next((s.rows for s in self.sections if s.title == title), [])
