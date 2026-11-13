import pytest

from src.domain.modules.case.entity import Alert
from src.domain.shared.exceptions import NotFoundError
from src.infra.agent.specialists.clarification_drafter import ClarificationDrafter
from src.infra.agent.specialists.evidence_analyst import EvidenceAnalyst
from tests.infra.agent.specialists.conftest import APP_ID, Case, RecordingModel, assert_model_safe, structured


def model_of(*answers: object) -> RecordingModel:
    return RecordingModel(script=list(answers))  # type: ignore[arg-type]


# --- Evidence Analyst ----------------------------------------------------------------------------


async def test_statement_findings_with_focus_filters(case: Case) -> None:
    model = model_of(
        structured(
            findings=["Сарын дундаж орлого 3,000,000₮, зарлага 2,400,000₮ — сард 600,000₮ үлддэг."],
            checks=["Мөрийтэй тоглоомын гүйлгээний тайлбар авах"],
            alerts=[
                {
                    "severity": "danger",
                    "title": "Мөрийтэй тоглоомын гүйлгээ",
                    "evidence": ["Мөрийтэй тоглоом: 120,000₮"],
                    "focus_direction": "out",
                    "focus_categories": ["Мөрийтэй тоглоом"],
                }
            ],
        )
    )
    out = await EvidenceAnalyst(model=model, **case.kwargs()).analyze("statement", APP_ID)

    assert out.kind == "statement"
    assert out.findings[0].startswith("Сарын дундаж орлого 3,000,000₮")
    assert out.evidence[0].source == "statement" and out.evidence[0].ref == "Хаан банк 2026-05-01 – 2026-10-31"
    alert = out.alerts[0]
    assert alert.source == "agent" and alert.id.startswith(f"agent-statement-{APP_ID}-")
    assert alert.focus is not None
    assert (alert.focus.doc, alert.focus.direction, alert.focus.categories) == ("st-1", "out", ["Мөрийтэй тоглоом"])
    src = model.payload()["source"]
    assert src["derived"] == {"free_cash": 600_000, "loan_share_pct": 15}
    assert "transactions" not in src
    assert_model_safe(model)


async def test_unknown_focus_category_is_retried_then_dropped(case: Case) -> None:
    bad = structured(
        findings=["Орлого тогтвортой."],
        checks=[],
        alerts=[{"severity": "warning", "title": "Сэжигтэй", "focus_categories": ["Казино-зохиомол"]}],
    )
    model = model_of(bad, bad)
    out = await EvidenceAnalyst(model=model, **case.kwargs()).analyze("statement", APP_ID)
    assert len(model.requests) == 2
    assert out.alerts == []
    assert out.findings == ["Орлого тогтвортой."]


async def test_khur_payload_drops_protected_attributes(case: Case) -> None:
    model = model_of(structured(findings=["НДШ-ээр тооцсон цалин 2,800,000₮."], checks=[], alerts=[]))
    out = await EvidenceAnalyst(model=model, **case.kwargs()).analyze("khur", APP_ID)
    labels = [i["label"] for i in model.payload()["source"]["summary"]]
    assert labels == ["Оршин суугаа хаяг", "НДШ-ээр тооцсон цалин"]
    assert out.evidence[0].ref == "ХУР 2026-11-05 14:58"
    assert_model_safe(model)


async def test_protected_mention_in_findings_falls_back_to_source_facts(case: Case) -> None:
    bad = structured(findings=["Эмэгтэй харилцагч."], checks=[], alerts=[])
    model = model_of(bad, bad)
    out = await EvidenceAnalyst(model=model, **case.kwargs()).analyze("zms", APP_ID)
    assert out.findings == ["Идэвхтэй зээл: 1", "Хугацаа хэтэрсэн: 0", "Нийт үлдэгдэл: 4,500,000₮"]
    assert "нас, хүйс" in str(model.requests[1][-1].content)


async def test_missing_source_is_not_found(case: Case) -> None:
    case.info = {}
    with pytest.raises(NotFoundError):
        await EvidenceAnalyst(model=model_of(), **case.kwargs()).analyze("khur", APP_ID)
    case.statements = []
    with pytest.raises(NotFoundError):
        await EvidenceAnalyst(model=model_of(), **case.kwargs()).analyze("statement", APP_ID)


# --- Clarification Drafter -----------------------------------------------------------------------


async def test_draft_from_model(case: Case) -> None:
    model = model_of(
        structured(
            questions=["Сүүлийн 3 сарын цалингийн тодорхойлолт ирүүлнэ үү."],
            message_draft="Сайн байна уу. Цалингийн тодорхойлолтоо ирүүлнэ үү.",
        )
    )
    out = await ClarificationDrafter(model=model, **case.kwargs()).draft(APP_ID)
    assert out.questions == ["Сүүлийн 3 сарын цалингийн тодорхойлолт ирүүлнэ үү."]
    assert out.message_draft.startswith("Сайн байна уу")
    payload = model.payload()
    assert payload["open_alerts"][0]["title"] == "2 идэвхтэй зээлтэй"
    assert payload["evidence_on_file"] == {"zms": True, "khur": True, "statement": True}
    assert_model_safe(model)


async def test_draft_falls_back_to_rule_questions(case: Case) -> None:
    case.statements = []
    case.info["khur"].income = 1_500_000
    case.alerts.append(
        Alert(id="x", severity="info", title="Шинэ харилцагч", source="rule"),
    )
    bad = structured(questions=["Таны регистр УБ12345678 зөв үү?"], message_draft="Төрсөн огноогоо бичнэ үү.")
    model = model_of(bad, bad)
    out = await ClarificationDrafter(model=model, **case.kwargs()).draft(APP_ID)
    assert out.questions == [
        "Мэдүүлсэн орлого 2,800,000₮ боловч ХУР (НДШ) 1,500,000₮ байна. "
        "Нэмэлт орлогоо баталгаажуулах баримт ирүүлнэ үү.",
        "Сүүлийн 6 сарын дансны хуулгаа ирүүлнэ үү.",
        "«2 идэвхтэй зээлтэй» — энэ талаар тайлбар өгнө үү.",
    ]
    assert all(q in out.message_draft for q in out.questions)
    # The model's own bad answer is never echoed back to it.
    assert_model_safe(model)
