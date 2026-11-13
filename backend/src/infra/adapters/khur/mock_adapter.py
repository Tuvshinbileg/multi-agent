"""ХУР (Төрийн мэдээлэл солилцооны систем) mock: same output as khur() in frontend/src/lib/mock/info-sources.ts.

The result carries birth date and gender because the real ХУР returns them and the officer sees them. They are
protected attributes: scoring never reads them and the advice service strips them before the LLM.
"""

from collections.abc import Callable

from src.domain.modules.external_info.entity import InfoFetchResult, InfoSection, InfoSubject, InfoSummaryItem
from src.domain.modules.external_info.service import IExternalInfoAdapter
from src.domain.shared.codes import InfoSource
from src.domain.shared.register import RegisterNo
from src.infra.adapters.zms.fixtures import MockPerson, fetched_at_now, find_person, format_mnt, js_round, pick

EMPLOYERS = ["Монгол Шуудан ХК", "Говь ХК", "АПУ ХК", "Тэсо ХХК", "Юнител ХХК"]
DISTRICTS = ["Баянзүрх", "Сүхбаатар", "Хан-Уул", "Чингэлтэй", "Баянгол"]
MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]


class KhurMockAdapter(IExternalInfoAdapter):
    source: InfoSource = "khur"

    def __init__(self, clock: Callable[[], str] = fetched_at_now):
        self._clock = clock

    async def fetch(self, register: RegisterNo) -> InfoFetchResult | None:
        person = find_person(register.value)
        if person is None:
            return None
        return build_khur(person, register.value, fetched_at=self._clock())


def decode_register(register_no: str) -> tuple[str, str]:
    """Birth date and gender encoded in a register (YYMMDD, month +20 for the 2000s; odd 9th digit = male)."""
    yy, mm, dd = int(register_no[2:4]), int(register_no[4:6]), register_no[6:8]
    year = 2000 + yy if mm > 20 else 1900 + yy
    month = mm - 20 if mm > 20 else mm
    gender = "Эрэгтэй" if int(register_no[8]) % 2 == 1 else "Эмэгтэй"
    return f"{year}-{month:02d}-{dd}", gender


def build_khur(p: MockPerson, register_no: str, *, fetched_at: str) -> InfoFetchResult:
    birth_date, gender = decode_register(register_no)
    pensioner = p.employment_type == "pensioner"
    insured = p.employment_type == "salaried"
    # Some declared incomes include pay that never reaches НДШ (bonuses, side work): the income check's gap case.
    salary = js_round(p.monthly_income * 0.8 / 10_000) * 10_000 if p.application_id % 4 == 0 else p.monthly_income

    if pensioner:
        income_item = InfoSummaryItem(label="Сарын тэтгэвэр", value=format_mnt(p.monthly_income))
        rows = [[m, "Нийгмийн даатгалын ерөнхий газар", format_mnt(p.monthly_income)] for m in MONTHS]
    elif insured:
        income_item = InfoSummaryItem(label="НДШ-ээр тооцсон цалин", value=format_mnt(salary))
        employer = pick(EMPLOYERS, p.application_id)
        rows = [[m, employer, format_mnt(salary), format_mnt(js_round(salary * 0.115))] for m in MONTHS]
    else:
        income_item = InfoSummaryItem(label="НДШ-ээр тооцсон цалин", value="Мэдээлэлгүй", tone="warning")
        rows = []

    vehicles = (
        [[f"{1000 + (p.application_id % 9000)} УБ{pick(['А', 'Б', 'В'], p.application_id)}", "Toyota Prius", "2015"]]
        if p.application_id % 2
        else []
    )
    estate = (
        [["Орон сууц", f"{pick(DISTRICTS, p.application_id + 1)} дүүрэг", "2020-06-18"]]
        if p.monthly_income >= 3_000_000
        else []
    )
    return InfoFetchResult(
        source="khur",
        fetched_at=fetched_at,
        subject=InfoSubject(full_name=p.full_name, register_masked=p.register_masked),
        income=salary if pensioner or insured else None,
        summary=[
            InfoSummaryItem(label="Төрсөн огноо", value=birth_date),
            InfoSummaryItem(label="Хүйс", value=gender),
            InfoSummaryItem(
                label="Оршин суугаа хаяг", value=f"Улаанбаатар, {pick(DISTRICTS, p.application_id)} дүүрэг"
            ),
            income_item,
        ],
        sections=[
            InfoSection(
                title="Тэтгэврийн олголт (сүүлийн 6 сар)"
                if pensioner
                else "Нийгмийн даатгалын шимтгэл (сүүлийн 6 сар)",
                columns=["Сар", "Олгогч", "Дүн"] if pensioner else ["Сар", "Ажил олгогч", "Цалин", "НДШ"],
                rows=rows,
                empty="Сүүлийн 6 сард шимтгэл төлөгдөөгүй (хувиараа эсвэл бизнес эрхлэгч).",
            ),
            InfoSection(
                title="Тээврийн хэрэгсэл",
                columns=["Улсын дугаар", "Марк", "Үйлдвэрлэсэн он"],
                rows=vehicles,
                empty="Бүртгэлтэй тээврийн хэрэгсэлгүй.",
            ),
            InfoSection(
                title="Үл хөдлөх хөрөнгө",
                columns=["Төрөл", "Хаяг", "Бүртгэсэн огноо"],
                rows=estate,
                empty="Бүртгэлтэй үл хөдлөх хөрөнгөгүй.",
            ),
        ],
    )
