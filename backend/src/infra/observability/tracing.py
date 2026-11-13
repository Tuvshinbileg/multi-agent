"""Agent tracing: Langfuse (self-hosted) through the LangChain callback, or nothing.

Every agent entry point (chat turn, specialist run, advice) asks `Tracing.config(name, ...)` for the
RunnableConfig to invoke with:
- top-level run (no parent): a fresh Langfuse CallbackHandler → its own trace, with session / tags / metadata;
- nested run (a specialist called by an Orchestrator tool): only `run_name`, so the parent's callbacks are
  inherited and the specialist shows up inside the chat trace instead of as a separate one.

Everything sent to Langfuse goes through `mask_payload` (register numbers → УБ****78), the same guard as the
model payloads. Tracing is off unless LANGFUSE_ENABLED=true and both keys are set.
"""

import json
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import var_child_runnable_config

from src.domain.modules.agents.privacy import scrub_text

log = logging.getLogger("los.tracing")


def mask_payload(data: Any) -> Any:
    """Register numbers masked anywhere in a trace payload (strings, nested dicts / lists, other objects)."""
    if data is None or isinstance(data, bool | int | float):
        return data
    if isinstance(data, str):
        return scrub_text(data)
    if isinstance(data, Mapping):
        return {k: mask_payload(v) for k, v in data.items()}
    if isinstance(data, Sequence) and not isinstance(data, bytes | bytearray):
        return [mask_payload(v) for v in data]
    try:  # messages, pydantic models, …: via JSON so nothing unmasked slips through
        from langfuse._utils.serializer import EventSerializer

        return mask_payload(json.loads(json.dumps(data, cls=EventSerializer, ensure_ascii=False)))
    except Exception:
        return scrub_text(str(data))


def _in_traced_run() -> bool:
    parent = var_child_runnable_config.get()
    return bool(parent and parent.get("callbacks"))


class Tracing:
    """No tracing: only names the run (a no-op for every backend)."""

    enabled = False

    def config(
        self,
        name: str,
        *,
        session_id: str | None = None,
        tags: Sequence[str] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> RunnableConfig:
        return {"run_name": name}

    def shutdown(self) -> None:
        return None


class LangfuseTracing(Tracing):
    enabled = True

    def __init__(self, *, public_key: str, secret_key: str, host: str, environment: str) -> None:
        from langfuse import Langfuse

        self._public_key = public_key
        self._client = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            base_url=host,
            environment=environment,
            mask=lambda *, data, **_: mask_payload(data),
        )

    def config(
        self,
        name: str,
        *,
        session_id: str | None = None,
        tags: Sequence[str] = (),
        metadata: Mapping[str, Any] | None = None,
    ) -> RunnableConfig:
        if _in_traced_run():
            return {"run_name": name}
        from langfuse.langchain import CallbackHandler

        meta: dict[str, Any] = dict(metadata or {})
        if session_id:
            meta["langfuse_session_id"] = session_id
        if tags:
            meta["langfuse_tags"] = list(tags)
        return {
            "run_name": name,
            "callbacks": [CallbackHandler(public_key=self._public_key)],
            "metadata": meta,
            "tags": list(tags),
        }

    def shutdown(self) -> None:
        try:
            self._client.shutdown()  # flushes pending spans
        except Exception as e:
            log.warning("langfuse shutdown failed: %s", type(e).__name__)


NO_TRACING = Tracing()


def make_tracing(
    *, enabled: bool, public_key: str | None, secret_key: str | None, host: str, environment: str
) -> Tracing:
    if not enabled:
        return NO_TRACING
    if not (public_key and secret_key):
        log.warning("LANGFUSE_ENABLED=true but LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY missing: tracing off")
        return NO_TRACING
    log.info("langfuse tracing on → %s", host)
    return LangfuseTracing(public_key=public_key, secret_key=secret_key, host=host, environment=environment)
