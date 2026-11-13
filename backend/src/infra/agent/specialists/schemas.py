"""What the model returns (with_structured_output). Code then turns these into domain entities.

Only text and choices come from the model: factors, numbers, ids and evidence references are added by code.
"""

from typing import Literal

from pydantic import BaseModel, Field


class AlertDraft(BaseModel):
    """A risk signal the model noticed that the rule engine did not already raise."""

    severity: Literal["danger", "warning", "info"]
    title: str = Field(description="Монголоор, богино (≤ 80 тэмдэгт).")
    detail: str | None = Field(default=None, description="Монголоор, 1 өгүүлбэр.")
    evidence: list[str] = Field(default_factory=list, description="Өгөгдлөөс яг хуулсан баримтууд.")


class CreditAnalysisOut(BaseModel):
    recommendation: Literal["approve", "reject", "request_info"] = Field(
        description="Скорын саналаас зөөлөн байж болохгүй (approve < request_info < reject)."
    )
    summary: str = Field(description="Монголоор, ≤ 3 өгүүлбэр. Тоог өгөгдлөөс яг хуулна.")
    alerts: list[AlertDraft] = Field(default_factory=list)


class EvidenceAlertDraft(AlertDraft):
    focus_direction: Literal["in", "out"] | None = Field(
        default=None, description="Зөвхөн хуулгад: орлого (in) эсвэл зарлага (out) талын гүйлгээ."
    )
    focus_categories: list[str] | None = Field(
        default=None, description="Зөвхөн хуулгад: өгөгдөлд байгаа ангиллын нэрс (яг хуулна)."
    )


class EvidenceFindingsOut(BaseModel):
    findings: list[str] = Field(description="Гол дүгнэлтүүд, монголоор, ≤ 5.")
    checks: list[str] = Field(description="Ажилтны шалгах зүйлс, монголоор, ≤ 5.")
    alerts: list[EvidenceAlertDraft] = Field(default_factory=list)


class ClarificationDraftOut(BaseModel):
    questions: list[str] = Field(description="Зээлдэгчээс асуух асуултууд, монголоор, ≤ 6.")
    message_draft: str = Field(description="Зээлдэгч рүү илгээх хүсэлтийн ноорог, монголоор, эелдэг.")
