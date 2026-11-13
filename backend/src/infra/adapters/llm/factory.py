"""The shared chat-model factory for every agent (Orchestrator, specialists, advice), plus the system prompt.

Providers (settings.LLM_PROVIDER):
- "aiand" (default): ai& (https://docs.aiand.com) through its OpenAI-compatible Chat Completions API
  (langchain-openai `ChatOpenAI` with base_url). Default model deepseek-ai/deepseek-v4.1-flash-1017.
- "anthropic": Claude through langchain-anthropic.

Settings are passed in by the Container (infra never imports src.config). Provider differences the rest of
the code must not care about live here: system-message caching hints, "no more tools" tool_choice, and the
structured-output method.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

Provider = Literal["aiand", "anthropic"]
StructuredMethod = Literal["json_schema", "function_calling"]

# backend/app/prompts/system_prompt.txt — generated from the frontend's OpenUI library (npm run prompt:gen).
# Never edit it by hand in the backend: one source of truth.
SYSTEM_PROMPT_PATH = Path(__file__).resolve().parents[4] / "app" / "prompts" / "system_prompt.txt"

# Shown in chat when no model is configured (no / empty LLM_API_KEY).
MODEL_NOT_CONFIGURED = "Чатын загвар тохируулагдаагүй байна (LLM_API_KEY)."


@dataclass(frozen=True, kw_only=True, slots=True)
class LlmConfig:
    provider: Provider
    api_key: SecretStr | str | None
    base_url: str | None = None  # OpenAI-compatible endpoint, e.g. https://api.aiand.com/v1
    reasoning_effort: str | None = None  # ai& reasoning models: none | low | high | xhigh | max


def load_system_prompt(path: Path = SYSTEM_PROMPT_PATH) -> str:
    return path.read_text(encoding="utf-8")


def _key(api_key: SecretStr | str | None) -> str | None:
    raw = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
    raw = (raw or "").strip()
    return raw or None


def make_chat_model(
    config: LlmConfig,
    model: str,
    *,
    max_tokens: int = 8192,
    timeout_s: float = 120.0,
    max_retries: int = 2,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
) -> BaseChatModel | None:
    """None without a key (missing, empty or blank): callers then fall back (chat answers "not configured",
    specialists / advice use their code texts) instead of failing inside httpx with an empty bearer token."""
    key = _key(config.api_key)
    if key is None:
        return None
    if config.provider == "anthropic":
        kwargs: dict[str, Any] = {
            "model": model,
            "api_key": SecretStr(key),
            "max_tokens": max_tokens,
            "default_request_timeout": timeout_s,
            "max_retries": max_retries,
        }
        if temperature is not None:
            kwargs["temperature"] = temperature
        return ChatAnthropic(**kwargs)

    effort = reasoning_effort or config.reasoning_effort
    oa: dict[str, Any] = {
        "model": model,
        "api_key": SecretStr(key),
        "base_url": config.base_url,
        "max_completion_tokens": max_tokens,
        "timeout": timeout_s,
        "max_retries": max_retries,
        "stream_usage": True,
    }
    if temperature is not None:
        oa["temperature"] = temperature
    if effort:
        oa["reasoning_effort"] = effort
    return ChatOpenAI(**oa)


def is_anthropic(model: BaseChatModel) -> bool:
    return isinstance(model, ChatAnthropic)


def system_message(model: BaseChatModel, prompt: str, extra: str | None = None) -> SystemMessage:
    """The large static prompt (~46KB) first, per-turn notes after it, so the cached prefix never changes.

    Anthropic needs an explicit cache breakpoint; ai& caches prefixes itself (cached_input price), and a
    plain string keeps the OpenAI-compatible request standard.
    """
    if is_anthropic(model):
        blocks: list[str | dict[str, Any]] = [{"type": "text", "text": prompt, "cache_control": {"type": "ephemeral"}}]
        if extra:
            blocks.append({"type": "text", "text": extra})
        return SystemMessage(content=blocks)
    return SystemMessage(content=f"{prompt}\n\n{extra}" if extra else prompt)


def tool_choice_none(model: BaseChatModel) -> Any:
    """'May not call tools' in the provider's own format (tools stay declared: the history holds tool calls)."""
    return {"type": "none"} if is_anthropic(model) else "none"


def structured_method(model: BaseChatModel) -> StructuredMethod:
    """Anthropic: native JSON schema (forced tool calling is unsupported on recent Claude models).
    ai&: tool calling, which every tool-capable model there supports."""
    return "json_schema" if is_anthropic(model) else "function_calling"
