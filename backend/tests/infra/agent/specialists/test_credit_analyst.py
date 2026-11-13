from src.domain.modules.case.entity import Alert
from src.domain.modules.scoring.scoring_service import ScoringService
from src.infra.agent.specialists.credit_analyst import CREDIT_ANALYST_GRAPH, CreditAnalyst
from tests.infra.agent.specialists.conftest import APP_ID, Case, RecordingModel, assert_model_safe, structured


def analyst(case: Case, *answers: object) -> tuple[CreditAnalyst, RecordingModel]:
    model = RecordingModel(script=list(answers))  # type: ignore[arg-type]
    return CreditAnalyst(model=model, **case.kwargs()), model


def expected_score(case: Case):  # type: ignore[no-untyped-def]
    return ScoringService().score(case.application, case.applicant)


async def test_numbers_and_factors_come_from_scoring_service(case: Case) -> None:
    sc = expected_score(case)
    a, model = analyst(
        case,
        structured(
            recommendation="approve",
            summary=f"Скор {sc.score}, DTI {sc.dti}% — орлого баталгаажсан тул батлахыг санал болгож байна.",
            alerts=[],
        ),
    )
    analysis, policy = await a.run(APP_ID)

    assert analysis.recommendation == "approve"
    assert analysis.factors == sc.factors
    assert str(sc.score) in analysis.summary and str(sc.dti) in analysis.summary
    payload = model.payload()
    assert payload["score"]["score"] == sc.score
    assert payload["score"]["dti"] == sc.dti
    assert [f["label"] for f in payload["score"]["factors"]] == [f.label for f in sc.factors]
    assert {e.source for e in analysis.evidence} == {"application", "score_model", "zms", "khur", "statement"}
    assert policy.status == "pass"
    assert len(model.requests) == 1


async def test_payload_has_no_register_protected_attributes_names_or_lines(case: Case) -> None:
    a, model = analyst(case, structured(recommendation="approve", summary="Эрсдэл бага.", alerts=[]))
    await a.analyze(APP_ID)
    assert_model_safe(model)
    khur = model.payload()["sources"]["khur"]
    assert "Төрсөн огноо" not in khur["sections"][0]["columns"]
    assert "УБ****78" in khur["sections"][1]["rows"][0][0]


async def test_invented_number_is_retried_once_with_the_reason(case: Case) -> None:
    sc = expected_score(case)
    a, model = analyst(
        case,
        structured(recommendation="approve", summary="Скор 999, эрсдэл бага.", alerts=[]),
        structured(recommendation="approve", summary=f"Скор {sc.score}, эрсдэл бага.", alerts=[]),
    )
    analysis = await a.analyze(APP_ID)
    assert len(model.requests) == 2
    retry = str(model.requests[1][-1].content)
    assert "999" in retry and "өгөгдөлд байхгүй тоо" in retry
    assert analysis.summary == f"Скор {sc.score}, эрсдэл бага."
    assert_model_safe(model)


async def test_two_bad_answers_fall_back_to_code(case: Case) -> None:
    sc = expected_score(case)
    bad = structured(
        recommendation="approve",
        summary="Харилцагчийн нас 35 тул эрсдэл бага.",
        alerts=[{"severity": "warning", "title": "Орлого 1,234,567₮ байна", "evidence": []}],
    )
    a, model = analyst(case, bad, bad)
    analysis = await a.analyze(APP_ID)
    assert len(model.requests) == 2
    assert analysis.summary == f"Скор {sc.score}, DTI {sc.dti}% — эрсдэл бага тул батлахыг санал болгож байна."
    assert all(x.source != "agent" or x.id.startswith("agent-policy") for x in analysis.alerts)


async def test_unparseable_answer_falls_back_to_code(case: Case) -> None:
    from langchain_core.messages import AIMessage

    a, model = analyst(case, AIMessage(content="no tool call"), AIMessage(content="still nothing"))
    analysis = await a.analyze(APP_ID)
    assert len(model.requests) == 2
    assert analysis.recommendation == expected_score(case).recommendation
    assert "schema" in str(model.requests[1][-1].content)


async def test_model_cannot_relax_the_score_recommendation(case: Case) -> None:
    case.applicant.overdue_loans = 2  # → high risk, reject
    case.application.amount = 40_000_000
    sc = expected_score(case)
    assert sc.recommendation == "reject"
    lenient = structured(recommendation="approve", summary="Эрсдэл бага.", alerts=[])
    a, model = analyst(case, lenient, lenient)
    analysis = await a.analyze(APP_ID)
    assert analysis.recommendation == "reject"
    assert "зөөлөн" in str(model.requests[1][-1].content)
    score_alert = next(x for x in analysis.alerts if x.id == f"agent-score-{APP_ID}")
    assert score_alert.severity == "danger" and str(sc.score) in score_alert.title


async def test_model_may_be_more_cautious_and_add_grounded_alerts(case: Case) -> None:
    a, _ = analyst(
        case,
        structured(
            recommendation="request_info",
            summary="Хуулгад мөрийтэй тоглоомын гүйлгээ 120,000₮ байгаа тул тодруулга авна.",
            alerts=[
                {
                    "severity": "warning",
                    "title": "Мөрийтэй тоглоомын зарлага",
                    "detail": "Сард 120,000₮ зарцуулсан.",
                    "evidence": ["Мөрийтэй тоглоом: 120,000₮"],
                }
            ],
        ),
    )
    analysis, policy = await a.run(APP_ID)
    assert analysis.recommendation == "request_info"
    agent = [x for x in analysis.alerts if x.source == "agent"]
    assert len(agent) == 1 and agent[0].id.startswith(f"agent-credit-{APP_ID}-")
    assert policy.status == "pass"


async def test_policy_guard_runs_last_and_surfaces_as_alert(case: Case) -> None:
    case.alerts = [
        Alert(id=f"rule-overdue-{APP_ID}", severity="danger", title="1 зээл хугацаа хэтэрсэн байна", source="rule")
    ]
    case.info["khur"].income = 1_000_000  # ХУР income short of declared
    a, _ = analyst(case, structured(recommendation="approve", summary="Эрсдэл бага.", alerts=[]))
    analysis, policy = await a.run(APP_ID)
    assert policy.status == "warn"
    assert any("ХУР" in r for r in policy.reasons)
    alert = next(x for x in analysis.alerts if x.id == f"agent-policy-{APP_ID}")
    assert alert.severity == "warning" and alert.evidence == policy.reasons


def test_graph_shape() -> None:
    nodes = set(CREDIT_ANALYST_GRAPH.get_graph().nodes)
    assert {"load", "analyze", "validate", "guard"} <= nodes
