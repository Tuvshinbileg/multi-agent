"""Langfuse tracing: off by default, register numbers masked, nested runs stay inside the parent trace."""

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableLambda

from src.infra.observability.tracing import NO_TRACING, LangfuseTracing, make_tracing, mask_payload


def test_off_without_flag_or_keys() -> None:
    assert (
        make_tracing(enabled=False, public_key="pk", secret_key="sk", host="http://x", environment="test") is NO_TRACING
    )
    assert (
        make_tracing(enabled=True, public_key=None, secret_key="sk", host="http://x", environment="test") is NO_TRACING
    )
    assert NO_TRACING.config("chat_turn", session_id="t1") == {"run_name": "chat_turn"}


def test_mask_payload_masks_registers_everywhere() -> None:
    data = {"a": "РД УБ12345678 байна", "b": [{"c": "ая98765432"}], "n": 5, "m": HumanMessage(content="УБ12345678")}
    out = mask_payload(data)
    text = str(out)
    assert "12345678" not in text and "98765432" not in text
    assert out["n"] == 5


async def test_top_level_gets_handler_nested_inherits() -> None:
    tracing = LangfuseTracing(
        public_key="pk-lf-test", secret_key="sk-lf-test", host="http://127.0.0.1:9", environment="test"
    )
    try:
        top = tracing.config("chat_turn", session_id="t1", tags=["chat"])
        assert top["callbacks"] and top["metadata"]["langfuse_session_id"] == "t1"

        async def inner(_: object) -> dict:
            return dict(tracing.config("credit_analyst"))

        nested = await RunnableLambda(inner).ainvoke(None, top)
        assert nested == {"run_name": "credit_analyst"}
    finally:
        tracing.shutdown()
