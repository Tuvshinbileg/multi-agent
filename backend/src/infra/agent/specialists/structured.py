"""One structured model call of a specialist graph: schema-checked, retried once with the reasons (agent-design §4)."""

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel

from src.domain.modules.agents.privacy import has_register, scrub_text
from src.infra.adapters.llm.factory import structured_method

MAX_RETRIES = 1
SPECIALIST_TAG = "specialist"  # lets the chat stream drop specialist tokens (they never reach the UI)


class UnsafePayloadError(RuntimeError):
    """A register number was about to be sent to the model. A bug: payloads are built scrubbed."""


def build_messages(system: str, payload: str, problems: list[str] | None = None) -> list[BaseMessage]:
    messages: list[BaseMessage] = [SystemMessage(content=system), HumanMessage(content=payload)]
    if problems:
        fix = "\n".join(f"- {p}" for p in problems)
        messages.append(
            HumanMessage(content=f"Өмнөх хариулт шаардлага хангаагүй:\n{fix}\nЗасаад бүтэн хариултаа дахин буцаа.")
        )
    return messages


def assert_safe(messages: list[BaseMessage]) -> None:
    for m in messages:
        text = m.content if isinstance(m.content, str) else str(m.content)
        if has_register(text) or scrub_text(text) != text:
            raise UnsafePayloadError("register number in a model payload")


async def ask[T: BaseModel](
    model: BaseChatModel, schema: type[T], messages: list[BaseMessage]
) -> tuple[T | None, str | None]:
    """(parsed, None) on success, (None, reason) when the answer does not fit the schema."""
    assert_safe(messages)
    runnable = model.with_structured_output(schema, include_raw=True, method=structured_method(model))
    out: Any = await runnable.ainvoke(messages, config={"tags": [SPECIALIST_TAG]})
    parsed = out.get("parsed") if isinstance(out, dict) else out
    if isinstance(parsed, schema):
        return parsed, None
    error = out.get("parsing_error") if isinstance(out, dict) else None
    reason = scrub_text(str(error))[:300] if error else "бүтэцтэй хариулт алга"
    return None, f"Хариулт schema-д тохирохгүй: {reason}"
