"""Synthetic people behind the ЗМС / ХУР mock adapters.

Copied from frontend/src/lib/mock/data.ts (APPLICATIONS) so the mocks answer exactly like the frontend mock
(frontend/src/lib/mock/info-sources.ts). Shared by the khur adapter too.
TODO(move): a neutral home such as infra/adapters/external_common/ once someone owns it.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from src.domain.shared.codes import EmploymentType


@dataclass(frozen=True, slots=True)
class MockPerson:
    """The fields of one mock application that the source mocks read (the applicant's latest one wins)."""

    application_id: int
    full_name: str
    register_no: str
    register_masked: str
    employment_type: EmploymentType
    monthly_income: int
    active_loans: int
    overdue_loans: int
    submitted_at: str


# fmt: off
_APPLICATIONS: tuple[MockPerson, ...] = (
    MockPerson(application_id=1023, full_name="Ганбаатар Бат-Эрдэнэ", register_no="УБ95031412", register_masked="УБ****12", employment_type="salaried", monthly_income=2_800_000, active_loans=1, overdue_loans=0, submitted_at="2026-10-21"),  # noqa: E501
    MockPerson(application_id=1031, full_name="Должинсүрэн Сарантуяа", register_no="ЧД88072147", register_masked="ЧД****47", employment_type="business_owner", monthly_income=6_500_000, active_loans=2, overdue_loans=0, submitted_at="2026-10-20"),  # noqa: E501
    MockPerson(application_id=1036, full_name="Энхтайван Тэмүүлэн", register_no="БЗ01110508", register_masked="БЗ****08", employment_type="salaried", monthly_income=1_900_000, active_loans=0, overdue_loans=0, submitted_at="2026-10-22"),  # noqa: E501
    MockPerson(application_id=1040, full_name="Батсүх Номин", register_no="СХ93042863", register_masked="СХ****63", employment_type="self_employed", monthly_income=2_200_000, active_loans=1, overdue_loans=1, submitted_at="2026-10-22"),  # noqa: E501
    MockPerson(application_id=1044, full_name="Мөнхбат Хулан", register_no="УЕ90120991", register_masked="УЕ****91", employment_type="salaried", monthly_income=4_100_000, active_loans=0, overdue_loans=0, submitted_at="2026-10-23"),  # noqa: E501
    MockPerson(application_id=1047, full_name="Цэрэндорж Ариунболд", register_no="ДГ61021825", register_masked="ДГ****25", employment_type="pensioner", monthly_income=950_000, active_loans=1, overdue_loans=0, submitted_at="2026-10-23"),  # noqa: E501
    MockPerson(application_id=1018, full_name="Оюунчимэг Гэрэлмаа", register_no="ХО87093074", register_masked="ХО****74", employment_type="salaried", monthly_income=3_300_000, active_loans=1, overdue_loans=0, submitted_at="2026-10-15"),  # noqa: E501
    MockPerson(application_id=958, full_name="Ганбаатар Бат-Эрдэнэ", register_no="УБ95031412", register_masked="УБ****12", employment_type="salaried", monthly_income=2_400_000, active_loans=1, overdue_loans=0, submitted_at="2025-11-03"),  # noqa: E501
    MockPerson(application_id=1012, full_name="Пүрэвдорж Билгүүн", register_no="ӨМ99062330", register_masked="ӨМ****30", employment_type="self_employed", monthly_income=1_400_000, active_loans=2, overdue_loans=2, submitted_at="2026-10-10"),  # noqa: E501
)
# fmt: on


def find_person(register_no: str) -> MockPerson | None:
    """findByRegister(...)[0]: the applicant's newest application."""
    matches = [p for p in _APPLICATIONS if p.register_no == register_no]
    return max(matches, key=lambda p: p.submitted_at) if matches else None


def js_round(value: float) -> int:
    """JavaScript Math.round (half up), so amounts match the frontend mock to the tugrik."""
    return math.floor(value + 0.5)


def format_mnt(value: int) -> str:
    """formatMNT: Intl.NumberFormat("mn-MN") → 4,840,000₮."""
    return f"{value:,}₮"


def fetched_at_now() -> str:
    """`new Date().toISOString().slice(0, 16).replace("T", " ")` — UTC minutes."""
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M")


def pick[T](items: list[T], seed: int) -> T:
    return items[seed % len(items)]
