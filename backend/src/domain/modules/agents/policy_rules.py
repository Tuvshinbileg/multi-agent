"""Policy Guard rules (docs/agent-design.md §2 #5): deterministic, code only.

A recommendation or a human decision is checked against lending policy and the case evidence. The guard never
blocks: `fail` and `warn` are shown to the officer, the final decision stays human.
Protected attributes (age, gender, birth date) are not inputs here by construction.
"""

from dataclasses import dataclass, field
from typing import Final, Literal

from src.domain.modules.agents.entity import PolicyCheck
from src.domain.modules.agents.privacy import has_register, protected_mentions
from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application
from src.domain.modules.case.entity import Alert
from src.domain.modules.scoring.entity import IncomeCheck, ScoreResult
from src.domain.shared.codes import AMOUNT_MAX, AMOUNT_MIN, DECISIONS, DTI_LIMIT, LOAN_TYPES, Decision

Severity = Literal["warn", "fail"]

# How cautious a decision is: a model may move a recommendation up this scale, never down.
CAUTION: Final[dict[Decision, int]] = {"approve": 0, "request_info": 1, "reject": 2}


@dataclass(kw_only=True, slots=True)
class PolicyFacts:
    application: Application
    applicant: Applicant
    score: ScoreResult
    alerts: list[Alert] = field(default_factory=list)
    income_checks: list[IncomeCheck] = field(default_factory=list)
    assessed: bool = True  # an AI assessment exists for the case
    recommendation: Decision | None = None  # the AI's recommendation, when assessed


@dataclass(kw_only=True, slots=True, frozen=True)
class PolicyFinding:
    severity: Severity
    reason: str


def _fmt(n: float) -> str:
    return str(int(n)) if float(n).is_integer() else f"{n:g}"


def approve_findings(f: PolicyFacts) -> list[PolicyFinding]:
    """What makes approving this case break policy (fail) or need a second look (warn)."""
    out: list[PolicyFinding] = []
    a, sc = f.application, f.score
    if sc.risk_level == "high":
        out.append(PolicyFinding(severity="fail", reason=f"Скор өндөр эрсдэлтэй ({sc.score}) — батлах боломжгүй."))
    if sc.dti >= DTI_LIMIT:
        out.append(PolicyFinding(severity="fail", reason=f"DTI {_fmt(sc.dti)}% нь {DTI_LIMIT}%-ийн босгоос давсан."))
    if f.applicant.overdue_loans > 0:
        out.append(PolicyFinding(severity="fail", reason=f"{f.applicant.overdue_loans} зээл хугацаа хэтэрсэн байна."))
    max_term = int(LOAN_TYPES[a.loan_type]["max_term"])
    if a.term_months > max_term:
        out.append(
            PolicyFinding(
                severity="fail",
                reason=f"Хугацаа {a.term_months} сар нь бүтээгдэхүүний дээд хязгаар {max_term} сараас хэтэрсэн.",
            )
        )
    if not AMOUNT_MIN <= a.amount <= AMOUNT_MAX:
        out.append(PolicyFinding(severity="fail", reason="Зээлийн дүн бүтээгдэхүүний хязгаараас гадуур байна."))
    if sc.risk_level == "medium":
        out.append(PolicyFinding(severity="warn", reason=f"Скор дунд эрсдэлтэй ({sc.score})."))
    short = [c for c in f.income_checks if c.short]
    for c in short:
        out.append(PolicyFinding(severity="warn", reason=f"{c.label}: орлого мэдүүлснээс 10%-иас илүү бага."))
    if f.income_checks and all(c.value is None for c in f.income_checks):
        out.append(
            PolicyFinding(
                severity="warn", reason="Орлого баталгаажаагүй (дансны хуулга, ХУР-ын НДШ-ийн мэдээлэл алга)."
            )
        )
    open_danger = [x for x in f.alerts if x.resolution is None and x.severity == "danger"]
    if open_danger:
        out.append(
            PolicyFinding(severity="warn", reason=f"{len(open_danger)} ноцтой анхааруулга шийдвэрлэгдээгүй байна.")
        )
    return out


def reject_findings(f: PolicyFacts) -> list[PolicyFinding]:
    """Rejecting a low-risk case with nothing against it needs a documented reason."""
    open_danger = [x for x in f.alerts if x.resolution is None and x.severity == "danger"]
    if f.score.risk_level == "low" and not open_danger:
        return [
            PolicyFinding(
                severity="warn",
                reason="Скор бага эрсдэлтэй, ноцтой анхааруулгагүй — татгалзах шалтгаанаа тайлбарт бичнэ үү.",
            )
        ]
    return []


def decision_findings(f: PolicyFacts, decision: Decision) -> list[PolicyFinding]:
    out: list[PolicyFinding] = []
    if not f.assessed:
        out.append(PolicyFinding(severity="warn", reason="Кейс AI-аар үнэлэгдээгүй байна."))
    if decision == "approve":
        out += approve_findings(f)
    elif decision == "reject":
        out += reject_findings(f)
    if f.recommendation is not None and decision != f.recommendation:
        out.append(
            PolicyFinding(
                severity="warn",
                reason=f"Шийдвэр AI-ийн саналаас («{DECISIONS[f.recommendation]}») өөр байна.",
            )
        )
    return out


def text_findings(texts: list[str]) -> list[PolicyFinding]:
    """Generated text (summary, alerts, drafts) must hold no register number and no protected attribute."""
    out: list[PolicyFinding] = []
    if any(has_register(t) for t in texts):
        out.append(PolicyFinding(severity="fail", reason="Хариултад регистрийн бүтэн дугаар орсон байна."))
    if any(protected_mentions(t) for t in texts):
        out.append(
            PolicyFinding(
                severity="fail",
                reason="Хариултад хамгаалагдсан шинж (нас, хүйс, төрсөн огноо) дурдагдсан байна.",
            )
        )
    return out


def to_check(findings: list[PolicyFinding]) -> PolicyCheck:
    reasons = list(dict.fromkeys(x.reason for x in findings))  # stable, no duplicates
    if any(x.severity == "fail" for x in findings):
        return PolicyCheck(status="fail", reasons=reasons)
    if findings:
        return PolicyCheck(status="warn", reasons=reasons)
    return PolicyCheck(status="pass", reasons=[])


def check_policy(f: PolicyFacts, decision: Decision, texts: list[str] | None = None) -> PolicyCheck:
    return to_check(decision_findings(f, decision) + text_findings(texts or []))


def floor_recommendation(proposed: Decision, model_floor: Decision) -> Decision:
    """The model may be more cautious than the score, never more lenient."""
    return proposed if CAUTION[proposed] >= CAUTION[model_floor] else model_floor
