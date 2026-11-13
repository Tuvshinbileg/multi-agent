"""orchestrator_graph.astream(...) → the frontend's ChatEvent order (docs/agent-design.md §5.2):

    tool* → alert* → assessment? → progress? → focus? → text* → done | error

- updates: every tool call of an `agent` turn → `tool` event.
- custom: side-effect events written by tools (already persisted) are buffered and flushed, in contract
  order, right before the first text (or before done / error).
- messages: only the Orchestrator's own `agent` node at the top level becomes text. A turn's text is held
  back until it is clearly the answer (an OpenUI program starts with "root") or the turn ends without tool
  calls; preamble text of a tool-calling turn is dropped, so no tool event can follow text.
"""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langgraph.errors import GraphRecursionError

from src.domain.modules.chat.entity import (
    AlertEvent,
    AssessmentEvent,
    ChatEvent,
    DoneEvent,
    ErrorEvent,
    FocusEvent,
    ProgressEvent,
    TextEvent,
    ToolEvent,
)

log = logging.getLogger("los.agent")

STREAM_MODES = ["messages", "custom", "updates"]
AGENT_NODE = "agent"


@dataclass
class _SideEffects:
    alerts: dict[str, AlertEvent] = field(default_factory=dict)  # by alert id, last wins
    assessment: AssessmentEvent | None = None
    progress: ProgressEvent | None = None
    focus: FocusEvent | None = None

    def add(self, event: object) -> None:
        if isinstance(event, AlertEvent):
            self.alerts[event.alert.id] = event
        elif isinstance(event, AssessmentEvent):
            self.assessment = event
        elif isinstance(event, ProgressEvent):
            self.progress = event
        elif isinstance(event, FocusEvent):
            self.focus = event
        else:
            log.warning("ignored custom stream event %s", type(event).__name__)

    def drain(self) -> list[ChatEvent]:
        out: list[ChatEvent] = [*self.alerts.values()]
        out += [e for e in (self.assessment, self.progress, self.focus) if e is not None]
        self.alerts.clear()
        self.assessment = self.progress = self.focus = None
        return out


def _text(message: BaseMessage) -> str:
    return str(message.text)  # text parts only (Anthropic content blocks or a plain string)


def _looks_like_program(text: str) -> bool:
    return text.lstrip().startswith("root")


class ChatEventAssembler:
    """Stateful translation of one turn's raw stream items into ChatEvents."""

    def __init__(self, *, live_text: bool = True) -> None:
        # live_text=False: a turn's text is only sent when the turn ends without tool calls. Needed for models
        # (e.g. DeepSeek on ai&) that may write a whole answer *and then* call a tool in the same turn: in the
        # OpenAI stream format the text arrives before the tool calls, so streaming it live duplicates answers.
        self._live_text = live_text
        self._effects = _SideEffects()
        self._text_started = False
        self._turn: object = None
        self._turn_tools = False
        self._live = False
        self._held = ""

    def _start_text(self) -> list[ChatEvent]:
        out: list[ChatEvent] = []
        if not self._text_started:
            self._text_started = True
            out += self._effects.drain()
        return out

    def _on_chunk(self, chunk: BaseMessage, meta: dict[str, Any]) -> list[ChatEvent]:
        if meta.get("langgraph_node") != AGENT_NODE or not isinstance(chunk, AIMessage | AIMessageChunk):
            return []
        turn = (meta.get("langgraph_step"), meta.get("checkpoint_ns"))
        if turn != self._turn:
            self._turn, self._turn_tools, self._live, self._held = turn, False, False, ""
        if chunk.tool_calls or (isinstance(chunk, AIMessageChunk) and chunk.tool_call_chunks):
            self._turn_tools, self._held = True, ""
        if self._turn_tools:
            return []
        text = _text(chunk)
        if not text:
            return []
        if self._live:
            return [TextEvent(delta=text)]
        self._held += text
        if not self._live_text or not _looks_like_program(self._held):
            return []
        self._live = True
        held, self._held = self._held, ""
        return [*self._start_text(), TextEvent(delta=held)]

    def _on_agent_update(self, update: Any) -> list[ChatEvent]:
        messages = update.get("messages", []) if isinstance(update, dict) else []
        final = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
        if final is None:
            return []
        out: list[ChatEvent] = []
        if final.tool_calls:
            self._held = ""
            if self._text_started:  # the answer already started; can't reorder — run silently
                log.warning("tool call after text; tool events not streamed")
                return []
            return [ToolEvent(name=tc["name"]) for tc in final.tool_calls]
        if not self._live:
            # Not streamed live: send the turn's final message whole. The node's own result is authoritative
            # (chunks of a discarded call in the same node, e.g. the empty-answer retry, are ignored).
            text = _text(final) or self._held
            self._held = ""
            if text:
                out += self._start_text()
                out.append(TextEvent(delta=text))
        self._live = False
        return out

    def feed(self, item: Any) -> list[ChatEvent]:
        """One item of astream(stream_mode=STREAM_MODES, subgraphs=True): (namespace, mode, payload)."""
        namespace, mode, payload = item
        if namespace:  # specialist subgraphs (A7) never stream to the UI
            return []
        if mode == "custom":
            self._effects.add(payload)
            if self._text_started:
                # Persisted already; the case page picks it up on reload. Streaming it now would break the order.
                log.warning("side-effect event after text; not streamed")
                self._effects.drain()
            return []
        if mode == "messages":
            chunk, meta = payload
            return self._on_chunk(chunk, meta)
        if mode == "updates" and isinstance(payload, dict) and AGENT_NODE in payload:
            return self._on_agent_update(payload[AGENT_NODE])
        return []

    def finish(self) -> list[ChatEvent]:
        """Side effects not sent yet (a turn that ended, or failed, before any text)."""
        return self._effects.drain()


ERROR_MESSAGE = "Туслах хариу өгч чадсангүй. Дахин оролдоно уу."
TOO_MANY_STEPS = "Асуулт хэт олон алхам шаардлаа. Асуултаа нарийвчлан дахин асууна уу."


async def chat_events(raw: AsyncIterator[Any], *, live_text: bool = True) -> AsyncIterator[ChatEvent]:
    """Wraps a raw astream; always ends with exactly one `done` or `error`."""
    asm = ChatEventAssembler(live_text=live_text)
    last: ChatEvent = DoneEvent()
    try:
        async for item in raw:
            for event in asm.feed(item):
                yield event
    except GraphRecursionError:
        log.warning("chat turn hit the recursion limit")
        last = ErrorEvent(message=TOO_MANY_STEPS)
    except Exception:
        log.exception("chat turn failed")  # message text is never logged
        last = ErrorEvent(message=ERROR_MESSAGE)
    for event in asm.finish():
        yield event
    yield last
