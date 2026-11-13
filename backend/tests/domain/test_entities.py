from datetime import datetime

import pytest

from src.domain.modules.application.entity import Application
from src.domain.modules.case.entity import Alert, Assessment, CaseProgress, DecisionRecord, ProgressEvent
from src.domain.shared.exceptions import ConflictError, ValidationError


def _app(**kw: object) -> Application:
    base: dict[str, object] = dict(
        id=1040,
        applicant_id=1,
        loan_type="auto",
        amount=32_000_000,
        term_months=48,
        employment_type="self_employed",
        monthly_income=2_200_000,
    )
    return Application(**{**base, **kw})  # type: ignore[arg-type]


def test_payment_and_dti_match_the_frontend_mock() -> None:
    a = _app()
    assert a.monthly_payment == 746_667
    assert a.dti() == 33.9  # same as mockScore for #1040
    assert a.dti(income=1_500_000) == 49.8


def test_validation_reports_each_field() -> None:
    with pytest.raises(ValidationError) as e:
        _app(amount=100, term_months=600, monthly_income=0).validate()
    assert set(e.value.errors) == {"amount", "term_months", "monthly_income"}


@pytest.mark.parametrize(
    ("decision", "step", "state"),
    [("approve", "contract", "active"), ("reject", "decision", "rejected"), ("request_info", "analysis", "waiting")],
)
def test_progress_after_decision(decision: str, step: str, state: str) -> None:
    p = CaseProgress(
        application_id=1,
        current_step="decision",
        state="active",
        events=[ProgressEvent(step="received", date="2026-10-22"), ProgressEvent(step="data_fetch", date="2026-10-23")],
    )
    nxt = p.after_decision(decision, on="2026-11-05")  # type: ignore[arg-type]
    assert (nxt.current_step, nxt.state) == (step, state)
    assert nxt.events[0].date == "2026-10-22"  # history kept
    assert [e.step for e in nxt.events][-1] == step


def test_decided_case_cannot_be_decided_again() -> None:
    p = CaseProgress(application_id=1, current_step="contract", state="active")
    with pytest.raises(ConflictError):
        p.after_decision("reject", on="2026-11-05")


def test_alert_resolution_needs_a_reason() -> None:
    a = Alert(id="rule-x", severity="warning", title="t", source="rule")
    with pytest.raises(ValidationError):
        a.resolve("dismissed", "  ", datetime.now())
    a.resolve("acknowledged", "Шалгасан", datetime.now())
    assert a.resolution and a.resolution.action == "acknowledged"


def test_assessment_records_one_decision() -> None:
    a = Assessment(
        application_id=1,
        recommendation="approve",
        score=790,
        risk_level="low",
        dti=20.0,
        factors=[],
        summary="",
        generated_at=datetime.now(),
    )
    a.record_decision(DecisionRecord(decision="approve", at=datetime.now()))
    with pytest.raises(ConflictError):
        a.record_decision(DecisionRecord(decision="reject", at=datetime.now()))


def test_request_info_is_not_final() -> None:
    from datetime import UTC, datetime

    from src.domain.modules.case.entity import Assessment, DecisionRecord
    from src.domain.shared.exceptions import ConflictError

    a = Assessment.__new__(Assessment)
    a.decision = None
    now = datetime.now(UTC)
    a.record_decision(DecisionRecord(decision="request_info", at=now))
    a.record_decision(DecisionRecord(decision="approve", at=now))
    assert a.decision is not None and a.decision.decision == "approve"
    import pytest

    with pytest.raises(ConflictError):
        a.record_decision(DecisionRecord(decision="reject", at=now))
