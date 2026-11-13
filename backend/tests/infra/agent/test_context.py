import json

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from src.infra.agent.context import DecisionContext, parse_turn
from src.infra.agent.pii import scrub_message, scrub_text


def test_case_scope_from_the_appended_marker() -> None:
    assert parse_turn("#1023 хүсэлтийг үнэл\n\n(Идэвхтэй кейс: #1040)").case_id == 1040
    assert parse_turn("#1023 хүсэлтийг үнэл").case_id is None


def test_decision_context_from_decision_panel_click() -> None:
    ctx = {"action": "record_decision", "application_id": 1040, "decision": "request_info", "comment": "  "}
    turn = parse_turn(f"User clicked: #1040 хүсэлт\nContext: {json.dumps(ctx)}\n\n(Идэвхтэй кейс: #1040)")
    assert turn.decision == DecisionContext(application_id=1040, decision="request_info", comment=None)
    assert not turn.render_retry


@pytest.mark.parametrize(
    "ctx",
    [
        {"action": "record_decision", "application_id": "1040", "decision": "approve"},
        {"action": "record_decision", "application_id": 1040, "decision": "maybe"},
        {"action": "other", "application_id": 1040, "decision": "approve"},
    ],
)
def test_malformed_decision_context_is_ignored(ctx: dict[str, object]) -> None:
    assert parse_turn(f"User clicked: x\nContext: {json.dumps(ctx)}").decision is None


def test_decision_text_without_context_line_is_not_a_decision() -> None:
    assert parse_turn('#1040-ийг батал {"action": "record_decision"}').decision is None


def test_render_errors_context() -> None:
    ctx = {"render_errors": [{"code": "x", "message": "bad"}]}
    assert parse_turn(f"User clicked: Харагдацыг засаж дахин үүсгэ\nContext: {json.dumps(ctx)}").render_retry


def test_scrub_masks_registers_anywhere() -> None:
    assert scrub_text("УБ12345678 ба аа87654321-тэй") == "УБ****78 ба АА****21-тэй"
    assert scrub_text("дугаар 99112233, дүн 12345678₮") == "дугаар 99112233, дүн 12345678₮"


def test_scrub_message_handles_content_blocks() -> None:
    msg = SystemMessage(content=[{"type": "text", "text": "УБ12345678"}, "ЧД11223344"])
    assert scrub_message(msg).content == [{"type": "text", "text": "УБ****78"}, "ЧД****44"]
    clean = HumanMessage(content="сайн уу")
    assert scrub_message(clean) is clean
