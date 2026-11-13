"""LOS codes and limits. Mirrors frontend/src/lib/los/domain.ts — change both together."""

from typing import Final, Literal

LoanType = Literal["consumer", "salary", "auto", "business", "mortgage"]
LOAN_TYPES: Final[dict[str, dict[str, str | int]]] = {
    "consumer": {"label": "Хэрэглээний", "max_term": 36},
    "salary": {"label": "Цалингийн", "max_term": 24},
    "auto": {"label": "Автомашины", "max_term": 60},
    "business": {"label": "Бизнесийн", "max_term": 60},
    "mortgage": {"label": "Орон сууцны", "max_term": 360},
}

EmploymentType = Literal["salaried", "self_employed", "business_owner", "pensioner"]
EMPLOYMENT_TYPES: Final[dict[str, str]] = {
    "salaried": "Цалинтай ажилтан",
    "self_employed": "Хувиараа хөдөлмөр эрхлэгч",
    "business_owner": "Бизнес эрхлэгч",
    "pensioner": "Тэтгэвэр авагч",
}

Status = Literal["new", "in_review", "approved", "rejected", "info_requested"]
Decision = Literal["approve", "reject", "request_info"]
DECISIONS: Final[dict[str, str]] = {
    "approve": "Батлах",
    "reject": "Татгалзах",
    "request_info": "Нэмэлт мэдээлэл хүсэх",
}

RiskLevel = Literal["low", "medium", "high"]
SCORE_MAX: Final = 1000
SCORE_BANDS: Final = {"low": 700, "medium": 550}  # >= low: low risk; >= medium: medium; else high
DTI_LIMIT: Final = 40
INCOME_TOLERANCE: Final = 0.1  # ±10% of declared income counts as confirmed

AMOUNT_MIN: Final = 500_000
AMOUNT_MAX: Final = 1_000_000_000
TERM_MIN: Final = 3

LoanStep = Literal["received", "data_fetch", "analysis", "decision", "contract", "disbursement"]
LOAN_STEP_CODES: Final[tuple[LoanStep, ...]] = (
    "received",
    "data_fetch",
    "analysis",
    "decision",
    "contract",
    "disbursement",
)
StepState = Literal["active", "waiting", "rejected", "done"]

InfoSource = Literal["zms", "khur"]
INFO_SOURCES: Final[dict[str, dict[str, str]]] = {
    "zms": {"label": "ЗМС", "description": "Зээлийн мэдээллийн сан"},
    "khur": {"label": "ХУР", "description": "Төрийн мэдээлэл солилцооны систем"},
}

Bank = Literal["khan", "golomt", "tdb", "state", "xac", "capitron", "bogd"]
BANKS: Final[dict[str, str]] = {
    "khan": "Хаан банк",
    "golomt": "Голомт банк",
    "tdb": "Худалдаа хөгжлийн банк",
    "state": "Төрийн банк",
    "xac": "Хас банк",
    "capitron": "Капитрон банк",
    "bogd": "Богд банк",
}
STATEMENT_MAX_MB: Final = 10

Tone = Literal["success", "warning", "danger"]
AlertSeverity = Literal["danger", "warning", "info"]
AlertSource = Literal["rule", "statement", "agent"]
AlertAction = Literal["acknowledged", "dismissed"]
ApplicantTab = Literal["profile", "history", "zms", "khur"]
AdviceKind = Literal["zms", "khur", "statement"]
