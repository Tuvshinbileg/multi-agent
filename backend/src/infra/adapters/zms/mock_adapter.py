"""ЗМС (Зээлийн мэдээллийн сан) mock: same output as zms() in frontend/src/lib/mock/info-sources.ts."""

from collections.abc import Callable

from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.external_info.service import IExternalInfoAdapter
from src.domain.shared.codes import LOAN_TYPES, InfoSource
from src.domain.shared.register import RegisterNo
from src.infra.adapters.zms.fixtures import MockPerson, fetched_at_now, find_person, format_mnt, js_round, pick

LENDERS = ["Хаан банк", "Голомт банк", "ХХБ", "Төрийн банк", "Хас банк"]


class ZmsMockAdapter(IExternalInfoAdapter):
    source: InfoSource = "zms"

    def __init__(self, clock: Callable[[], str] = fetched_at_now):
        self._clock = clock

    async def fetch(self, register: RegisterNo) -> InfoFetchResult | None:
        person = find_person(register.value)
        if person is None:
            return None
        return build_zms(person, fetched_at=self._clock())


def build_zms(p: MockPerson, *, fetched_at: str) -> InfoFetchResult:
    active: list[list[str]] = []
    balance = 0
    for i in range(p.active_loans):
        amount = js_round(p.monthly_income * (4 + i * 3) / 100_000) * 100_000
        remaining = js_round(amount * 0.55)
        balance += remaining
        active.append(
            [
                pick(LENDERS, p.application_id + i),
                str(LOAN_TYPES["auto" if i % 2 else "consumer"]["label"]),
                format_mnt(amount),
                format_mnt(remaining),
                "Хугацаа хэтэрсэн" if i < p.overdue_loans else "Хэвийн",
                f"202{4 + (i % 2)}-0{3 + i}-15",
            ]
        )
    closed = [
        [pick(LENDERS, p.application_id + 3), str(LOAN_TYPES["salary"]["label"]), format_mnt(3_000_000)]
        + ["2023-02-10", "2024-02-10"]
    ]
    overdue = p.overdue_loans > 0
    return InfoFetchResult(
        source="zms",
        fetched_at=fetched_at,
        subject=InfoSubject(full_name=p.full_name, register_masked=p.register_masked),
        summary=[
            InfoSummaryItem(label="Идэвхтэй зээл", value=str(p.active_loans)),
            InfoSummaryItem(label="Нийт үлдэгдэл", value=format_mnt(balance)),
            InfoSummaryItem(
                label="Хугацаа хэтэрсэн", value=str(p.overdue_loans), tone="danger" if overdue else "success"
            ),
            InfoSummaryItem(
                label="Зээлийн түүх",
                value="Эрсдэлтэй" if overdue else "Хэвийн",
                tone="warning" if overdue else "success",
            ),
        ],
        sections=[
            InfoSection(
                title="Идэвхтэй зээлүүд",
                columns=["Байгууллага", "Төрөл", "Олгосон дүн", "Үлдэгдэл", "Ангилал", "Олгосон огноо"],
                rows=active,
                empty="Идэвхтэй зээлгүй.",
            ),
            InfoSection(
                title="Хаагдсан зээлүүд",
                columns=["Байгууллага", "Төрөл", "Олгосон дүн", "Олгосон огноо", "Хаасан огноо"],
                rows=closed,
            ),
        ],
    )
