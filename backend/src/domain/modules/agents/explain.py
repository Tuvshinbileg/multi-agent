"""Deterministic texts and alerts of the specialist agents.

Used as the agents' own output where the wording is fixed (same as the frontend mock) and as the fallback when
the model's answer fails validation twice. No I/O.
"""

import hashlib
from typing import Final

from src.domain.modules.agents.entity import Evidence, PolicyCheck
from src.domain.modules.case.entity import Alert
from src.domain.modules.external_info.entity import InfoFetchResult
from src.domain.modules.scoring.entity import IncomeCheck, ScoreResult
from src.domain.modules.statement.entity import DocFocus, StatementAnalysis
from src.domain.shared.codes import BANKS, DECISIONS, INFO_SOURCES

_SUMMARY: Final[dict[str, str]] = {
    "approve": "эрсдэл бага тул батлахыг санал болгож байна.",
    "reject": "эрсдэл өндөр тул татгалзахыг санал болгож байна.",
    "request_info": "нэмэлт баримт (орлогын тодорхойлолт) авахыг санал болгож байна.",
}


def _num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def mnt(value: int) -> str:
    return f"{value:,}₮"


def score_summary(sc: ScoreResult) -> str:
    """Same wording as frontend/src/lib/mock/assessments.ts `mockAssessment`."""
    return f"Скор {sc.score}, DTI {_num(sc.dti)}% — {_SUMMARY[sc.recommendation]}"


def score_alert(application_id: int, sc: ScoreResult) -> list[Alert]:
    """The agent alert of the mock's evaluate() for a medium / high risk score."""
    if sc.risk_level == "low":
        return []
    high = sc.risk_level == "high"
    return [
        Alert(
            id=f"agent-score-{application_id}",
            severity="danger" if high else "warning",
            title=f"Скор өндөр эрсдэлтэй: {sc.score}"
            if high
            else f"Скор дунд эрсдэлтэй: {sc.score}, нэмэлт баримт хэрэгтэй",
            detail=f'AI "{DECISIONS[sc.recommendation]}" гэж санал болгож байна. Эцсийн шийдвэрийг та гаргана.',
            evidence=[f"{f.label}: {f.detail}" for f in sc.factors if f.impact == "negative"],
            source="agent",
        )
    ]


def policy_alert(application_id: int, check: PolicyCheck) -> list[Alert]:
    """Policy Guard warn / fail as an agent alert on the case (never blocks the decision)."""
    if check.status == "pass":
        return []
    fail = check.status == "fail"
    return [
        Alert(
            id=f"agent-policy-{application_id}",
            severity="danger" if fail else "warning",
            title="Бодлогын шалгалт: зөрчилтэй" if fail else "Бодлогын шалгалт: анхаарах зүйлтэй",
            detail="Эцсийн шийдвэрийг та гаргана.",
            evidence=list(check.reasons),
            source="agent",
        )
    ]


def agent_alert_id(scope: str, application_id: int, title: str) -> str:
    """Stable per signal: the same title on the same case keeps its id across runs."""
    digest = hashlib.sha1(title.strip().lower().encode()).hexdigest()[:8]
    return f"agent-{scope}-{application_id}-{digest}"


def info_evidence(info: InfoFetchResult) -> Evidence:
    return Evidence(source=info.source, ref=f"{INFO_SOURCES[info.source]['label']} {info.fetched_at}")


def statement_ref(st: StatementAnalysis) -> str:
    return f"{BANKS[st.bank]} {st.period_from} – {st.period_to}"


def statement_evidence(st: StatementAnalysis) -> Evidence:
    return Evidence(
        source="statement",
        ref=statement_ref(st),
        focus=DocFocus(label=f"Дансны хуулга · {statement_ref(st)}", doc=st.id),
    )


def fallback_questions(
    declared_income: int,
    income_checks: list[IncomeCheck],
    alerts: list[Alert],
    has_statement: bool,
) -> list[str]:
    """Questions for the borrower from the open signals when the model's draft can't be used."""
    questions: list[str] = []
    for c in income_checks:
        if c.short and c.value is not None:
            questions.append(
                f"Мэдүүлсэн орлого {mnt(declared_income)} боловч {c.label} {mnt(c.value)} байна. "
                "Нэмэлт орлогоо баталгаажуулах баримт ирүүлнэ үү."
            )
    if not has_statement:
        questions.append("Сүүлийн 6 сарын дансны хуулгаа ирүүлнэ үү.")
    for a in alerts:
        if a.resolution is None and a.severity in ("danger", "warning"):
            questions.append(f"«{a.title}» — энэ талаар тайлбар өгнө үү.")
    if not questions:
        questions.append("Орлогын тодорхойлолт (ажил олгогчоос) ирүүлнэ үү.")
    return list(dict.fromkeys(questions))[:6]


def fallback_message(questions: list[str]) -> str:
    lines = "\n".join(f"- {q}" for q in questions)
    return (
        "Сайн байна уу. Таны зээлийн хүсэлтийг шийдвэрлэхэд дараах нэмэлт мэдээлэл шаардлагатай байна:\n"
        f"{lines}\n"
        "Мэдээллээ ирүүлсний дараа хүсэлтийг үргэлжлүүлэн шийдвэрлэнэ."
    )
