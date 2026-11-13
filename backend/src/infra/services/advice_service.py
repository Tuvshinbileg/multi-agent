"""POST /api/advice: Claude (LIGHT_MODEL) reads an already-fetched result and returns the Advice shape.

Privacy before the model:
- protected attributes (age/Нас, birth date/Төрсөн огноо, gender/Хүйс) are removed wherever they appear — as dict
  keys, as {label, value} summary items or as table columns — matched case-insensitively in Mongolian and English;
- any full register number left in a string is masked (УБ****12).
When there is no model (no API key) or the model fails / answers off-shape, the rule-based advice of the frontend
mock (frontend/src/lib/mock/advice.ts) is returned instead.
"""

import json
import logging
import math
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field
from pydantic import ValidationError as PydanticValidationError

from src.domain.modules.agents.entity import Advice, AdvicePoint, AdviceRequest
from src.domain.modules.agents.service import IAdviceService
from src.domain.shared.exceptions import ExternalServiceError
from src.domain.shared.protected import is_protected, mask_text, sanitize
from src.infra.observability.tracing import NO_TRACING, Tracing

__all__ = ["AdviceService", "is_protected", "rule_advice", "sanitize"]

log = logging.getLogger("los.advice")

# ---------------------------------------------------------------- model client
# The model comes from the shared factory (src/infra/adapters/llm/factory.make_chat_model, settings.LIGHT_MODEL,
# temperature 0, 1500 tokens, 30 s, 1 retry). None without a key: the service then uses the rules.


# ---------------------------------------------------------------- sanitizing

SYSTEM_PROMPT = """Чи банкны зээлийн мэргэжилтэнд туслах шинжээч.
Өгөгдсөн гадаад эх сурвалжийн мэдээлэл (ЗМС, ХУР) эсвэл дансны хуулгын шинжилгээг уншаад зээлийн шийдвэрт хэрэгтэй
товч зөвлөгөө монгол хэлээр өгнө.
Дүрэм:
- Зөвхөн өгөгдөлд байгаа баримт, тоог ашигла. Шинэ тоо зохиож, тооцоолж болохгүй.
- Нас, хүйс, төрсөн огноо зэрэг хамгаалагдсан шинжийг хэзээ ч дурдахгүй, дүгнэлтэд ашиглахгүй.
- Шийдвэрийг хүн гаргана: зөвлөмж бол санал, шийдвэр биш.
Зөвхөн нэг JSON объект буцаа (тайлбар, markdown хүрээ хэрэггүй):
{"verdict": "positive" | "caution" | "negative",
 "headline": "<нэг өгүүлбэр>",
 "summary": "<2-3 өгүүлбэр>",
 "points": [{"label": "<богино>", "detail": "<нэг өгүүлбэр>", "tone": "success" | "warning" | "danger"}],
 "recommendations": ["<хийх алхам>"]}"""

KIND_LABEL = {"zms": "ЗМС (Зээлийн мэдээллийн сан)", "khur": "ХУР (төрийн мэдээлэл)", "statement": "Дансны хуулга"}
MAX_DATA_CHARS = 20_000


def build_messages(kind: str, data: Any) -> list[SystemMessage | HumanMessage]:
    """The only customer data that reaches the model: the sanitized `data`. Subject / application id are not sent."""
    payload = json.dumps(sanitize(data), ensure_ascii=False)[:MAX_DATA_CHARS]
    return [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=f"Эх сурвалж: {KIND_LABEL.get(kind, kind)}\nӨгөгдөл (JSON):\n{payload}"),
    ]


class _PointOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str = Field(min_length=1)
    detail: str = Field(min_length=1)
    tone: Literal["success", "warning", "danger"]


class _AdviceOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verdict: Literal["positive", "caution", "negative"]
    headline: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    points: list[_PointOut] = Field(min_length=1, max_length=8)
    recommendations: list[str] = Field(max_length=8)


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):  # Anthropic content blocks
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def parse_advice(text: str) -> _AdviceOut:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the model answer")
    return _AdviceOut.model_validate_json(text[start : end + 1])


# ---------------------------------------------------------------- service


def _now() -> datetime:
    return datetime.now(UTC)


class AdviceService(IAdviceService):
    def __init__(
        self,
        chat_model: BaseChatModel | None = None,
        clock: Callable[[], datetime] = _now,
        tracing: Tracing = NO_TRACING,
    ):
        self._model = chat_model
        self._clock = clock
        self._tracing = tracing

    async def advise(self, request: AdviceRequest) -> Advice:
        data = sanitize(request.data)
        if self._model is not None:
            try:
                answer = await self._model.ainvoke(
                    build_messages(request.kind, data), self._tracing.config("advice", tags=["advice", request.kind])
                )
                out = parse_advice(_text_of(answer.content))
                return Advice(
                    verdict=out.verdict,
                    headline=mask_text(out.headline),
                    summary=mask_text(out.summary),
                    points=[AdvicePoint(label=p.label, detail=mask_text(p.detail), tone=p.tone) for p in out.points],
                    recommendations=[mask_text(r) for r in out.recommendations],
                    generated_at=self._clock(),
                )
            except (PydanticValidationError, ValueError) as e:
                log.warning("advice model answer off-shape, using rules: %s", type(e).__name__)
            except Exception as e:  # network, auth, rate limit, timeout — any model failure
                log.warning("advice model failed, using rules: %s", type(e).__name__)
        try:
            draft = rule_advice(request.kind, data)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            raise ExternalServiceError("advice: model unavailable and the data does not fit the rules") from e
        return Advice(**draft, generated_at=self._clock())


# ---------------------------------------------------------------- rules (port of frontend/src/lib/mock/advice.ts)


def _fmt(v: float) -> str:
    return f"{_js_round(v):,}₮"


def _js_round(v: float) -> int:
    return math.floor(v + 0.5)


def _num(v: str | None) -> int:
    digits = re.sub(r"\D", "", v or "")
    return int(digits) if digits else 0


def _summary_value(d: dict[str, Any], label: str) -> str | None:
    return next((s.get("value") for s in d.get("summary", []) if s.get("label") == label), None)


def _section_rows(d: dict[str, Any], title: str) -> int:
    return next((len(s.get("rows", [])) for s in d.get("sections", []) if s.get("title") == title), 0)


def _point(label: str, detail: str, tone: Literal["success", "warning", "danger"]) -> AdvicePoint:
    return AdvicePoint(label=label, detail=detail, tone=tone)


def _zms(d: dict[str, Any]) -> dict[str, Any]:
    active = _num(_summary_value(d, "Идэвхтэй зээл"))
    overdue = _num(_summary_value(d, "Хугацаа хэтэрсэн"))
    balance = _summary_value(d, "Нийт үлдэгдэл") or "—"
    closed = _section_rows(d, "Хаагдсан зээлүүд")
    points = [
        _point("Хугацаа хэтрэлт", f"{overdue} зээл хугацаа хэтэрсэн ангилалд байна.", "danger")
        if overdue > 0
        else _point("Хугацаа хэтрэлт", "Идэвхтэй зээлүүд бүгд хэвийн ангилалтай.", "success"),
        _point(
            "Зээлийн ачаалал",
            f"{active} идэвхтэй зээл, нийт үлдэгдэл {balance}.",
            "warning" if active >= 2 else "success",
        ),
    ]
    if closed > 0:
        points.append(_point("Зээлийн түүх", f"{closed} зээлээ хугацаанд нь хаасан түүхтэй.", "success"))
    if overdue > 0:
        return {
            "verdict": "negative",
            "headline": "Хугацаа хэтэрсэн зээлтэй — шинэ зээл олгох эрсдэл өндөр",
            "summary": "ЗМС-д хугацаа хэтэрсэн зээл бүртгэлтэй байна. Энэ зээлийг барагдуулах хүртэл шинэ зээл "
            "олгохыг зөвлөхгүй, эсвэл нэмэлт барьцаа шаардана.",
            "points": points,
            "recommendations": [
                "Хугацаа хэтэрсэн шалтгааны тайлбар, төлөлтийн төлөвлөгөө авах",
                "Хэтэрсэн зээлийг барагдуулсны дараа дахин хянах",
                "Шаардлагатай бол нэмэлт барьцаа, батлан даагч шаардах",
            ],
        }
    busy = active >= 2
    return {
        "verdict": "caution" if busy else "positive",
        "headline": "Зээлийн түүх цэвэр, гэхдээ ачаалал анхаарах түвшинд" if busy else "Зээлийн түүх цэвэр",
        "summary": "Хугацаа хэтрэлтгүй ч хэд хэдэн идэвхтэй зээлтэй тул шинэ зээлийн сарын төлөлтийг одоогийн "
        "төлөлтүүдтэй нийлүүлж DTI-г шалгана уу."
        if busy
        else "ЗМС-ийн мэдээллээр зээлийн сахилга бат сайн. Орлогоо баталгаажуулсны дараа үнэлгээг үргэлжлүүлж болно.",
        "points": points,
        "recommendations": [
            "ХУР-аас НДШ-ийн мэдээлэл татаж орлогыг баталгаажуулах",
            "Нийт сарын төлөлтийг тооцож DTI шалгах",
        ],
    }


def _khur(d: dict[str, Any]) -> dict[str, Any]:
    sections = d.get("sections", [])
    insurance = sections[0] if sections else None
    pensioner = bool(insurance and str(insurance.get("title", "")).startswith("Тэтгэвр"))
    months = len(insurance.get("rows", [])) if insurance else 0
    vehicles = _section_rows(d, "Тээврийн хэрэгсэл")
    estate = _section_rows(d, "Үл хөдлөх хөрөнгө")
    income = _summary_value(d, "Сарын тэтгэвэр" if pensioner else "НДШ-ээр тооцсон цалин")
    if months >= 6:
        what = "тэтгэвэр авсан" if pensioner else "НДШ төлөгдсөн"
        income_point = _point(
            "Тэтгэвэр" if pensioner else "Тогтмол орлого",
            f"Сүүлийн {months} сар тасралтгүй {what}, сард {income}.",
            "success",
        )
    else:
        income_point = _point("Тогтмол орлого", "Сүүлийн 6 сард НДШ төлөгдөөгүй — орлого баталгаажаагүй.", "warning")
    if estate + vehicles > 0:
        parts = [p for p in (estate and f"{estate} үл хөдлөх", vehicles and f"{vehicles} тээврийн хэрэгсэл") if p]
        assets = _point("Хөрөнгө", ", ".join(str(p) for p in parts) + " бүртгэлтэй.", "success")
    else:
        assets = _point("Хөрөнгө", "Бүртгэлтэй үл хөдлөх хөрөнгө, тээврийн хэрэгсэлгүй.", "warning")
    points = [income_point, assets]
    if months < 6:
        return {
            "verdict": "caution",
            "headline": "Албан орлого ХУР-аар баталгаажаагүй",
            "summary": "НДШ-ийн бүртгэл байхгүй тул орлогыг өөр эх сурвалжаас баталгаажуулах шаардлагатай. "
            "Хувиараа болон бизнес эрхлэгчдэд дансны хуулга хамгийн найдвартай.",
            "points": points,
            "recommendations": [
                "Сүүлийн 6 сарын дансны хуулга авч шинжлэх",
                "Бизнесийн үйл ажиллагааны баримт (татварын тайлан, гэрээ) авах",
                "Бүртгэлтэй хөрөнгийг барьцаанд авах боломжийг судлах"
                if estate + vehicles > 0
                else "Барьцаа эсвэл батлан даагч шаардах",
            ],
        }
    return {
        "verdict": "positive",
        "headline": "Тэтгэврийн орлого тогтвортой" if pensioner else "Албан орлого баталгаажсан",
        "summary": "Тэтгэврийн орлого тогтмол тул эргэн төлөлтийн эх үүсвэр тодорхой. Зээлийн хугацааг насны "
        "хязгаартай уялдуулна уу."
        if pensioner
        else "ХУР-ын НДШ-ийн бүртгэл маягтад заасан орлоготой нийцэж байна. Орлогын баталгааны нэмэлт баримт "
        "шаардлагагүй.",
        "points": points,
        "recommendations": [
            "ЗМС-ээс зээлийн түүх шалгах",
            "Зээлийн хугацааг тэтгэвэр авагчийн бодлоготой тулгах"
            if pensioner
            else "НДШ-ийн цалинг ашиглан DTI тооцох",
        ],
    }


def _statement(d: dict[str, Any]) -> dict[str, Any]:
    avg_in, avg_out, loans = float(d["avg_inflow"]), float(d["avg_outflow"]), float(d["loan_payments"])
    free = avg_in - avg_out
    loan_share = loans / avg_in if avg_in else 0.0

    def rnd(v: float) -> int:
        return max(0, _js_round(v / 10_000) * 10_000)

    # Demo guideline: total repayments up to 45% of income, but never more than the cash actually left over.
    dti_cap = rnd(avg_in * 0.45 - loans)
    capacity = min(dti_cap, rnd(free))
    min_balance = min(float(b["balance"]) for b in d["balance_trend"])
    gambling = next((c for c in d.get("outflow_by_category", []) if c.get("category") == "Мөрийтэй тоглоом"), None)
    salary = d.get("salary")
    points = [
        _point("Цалин", f"{salary['employer']}-аас сар бүр {_fmt(salary['amount'])} орж байна.", "success")
        if salary
        else _point("Цалин", "Тогтмол цалингийн орлого илрээгүй — орлого тогтворгүй байж болзошгүй.", "warning"),
        _point("Мөнгөн урсгал", f"Сард дунджаар {_fmt(free)} хуримтлагддаг.", "success")
        if free > avg_in * 0.1
        else _point("Мөнгөн урсгал", f"Сарын чөлөөт мөнгө {_fmt(free)} — нөөц бага.", "warning"),
        _point("Бусад зээл", f"Орлогын {_js_round(loan_share * 100)}% бусад зээлийн төлөлтөд явдаг.", "danger")
        if loan_share > 0.3
        else _point(
            "Бусад зээл",
            f"Бусад зээлийн төлөлт {_fmt(loans)}/сар (орлогын {_js_round(loan_share * 100)}%).",
            "success",
        ),
        _point(
            "Хамгийн бага үлдэгдэл",
            f"{_fmt(min_balance)} — цалингийн өмнөх үед данс "
            f"{'бараг хоосордог' if min_balance < free else 'нөөцтэй үлддэг'}.",
            "warning" if min_balance < free else "success",
        ),
    ]
    if gambling:
        points.append(_point("Мөрийтэй тоглоом", f"Сард дунджаар {_fmt(gambling['amount'])} зарцуулдаг.", "danger"))
    negative = bool(gambling) or loan_share > 0.3
    caution = not salary or free <= avg_in * 0.1
    if capacity < dti_cap:
        tail = (
            f"DTI 45%-иар {_fmt(dti_cap)} хүртэл болох ч бодит чөлөөт мөнгө {_fmt(rnd(free))} тул шинэ зээлийн "
            f"сарын төлөлт {_fmt(capacity)}-өөс хэтрэхгүй байх нь зүйтэй."
        )
    else:
        tail = (
            f"Нийт төлөлтийг орлогын 45%-д барихад шинэ зээлийн сарын төлөлт {_fmt(capacity)}-өөс "
            "хэтрэхгүй байх нь зүйтэй."
        )
    recommendations = [f"Хүсэж буй зээлийн сарын төлөлтийг {_fmt(capacity)}-тэй тулгах"]
    if not salary:
        recommendations.append("Орлогын эх үүсвэрийг тодруулах (гэрээ, НДШ, татварын тайлан)")
    if gambling:
        recommendations.append("Мөрийтэй тоглоомын гүйлгээний талаар тайлбар авах")
    if loan_share > 0.3:
        recommendations.append("Бусад зээлээ нэгтгэх эсвэл бууруулах санал тавих")
    recommendations.append("ЗМС-ийн мэдээлэлтэй зээлийн төлөлтийг тулгаж шалгах")
    return {
        "verdict": "negative" if negative else "caution" if caution else "positive",
        "headline": "Эрсдэлтэй зарлагын хэв маяг илэрсэн"
        if negative
        else "Эргэн төлөх чадвар хязгаартай"
        if caution
        else f"Сард {_fmt(capacity)} хүртэлх төлөлт даах боломжтой",
        "summary": f"{d['period_from']} – {d['period_to']} хугацааны {d['transaction_count']} гүйлгээнд үндэслэв. "
        f"Сарын дундаж орлого {_fmt(avg_in)}, зарлага {_fmt(avg_out)}. {tail}",
        "points": points,
        "recommendations": recommendations,
    }


def rule_advice(kind: str, data: Any) -> dict[str, Any]:
    """mockAdvice() without generated_at. Raises KeyError/TypeError/... when `data` does not fit `kind`."""
    if not isinstance(data, dict):
        raise TypeError("advice data must be an object")
    if kind == "statement":
        return _statement(data)
    if kind == "zms":
        return _zms(data)
    if kind == "khur":
        return _khur(data)
    raise ValueError(f"unknown advice kind {kind!r}")
