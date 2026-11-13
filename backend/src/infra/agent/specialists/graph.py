"""The shared LangGraph shape of a specialist (docs/agent-design.md §5.1).

    load (services, code: score / DTI / income) → analyze (with_structured_output)
      → validate ─┬─ problems and a retry left → analyze (once, with the reasons)
                  └─ else → finish (fallback where the model failed) → [guard] → END

Graphs are compiled once at import; per-call dependencies (services, chat model) come in the runtime context.
No checkpointer: a specialist run is one-shot. Without a model (no API key) or when the model call fails, `finish`
gets no draft and the specialist answers with its code-made texts.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar, TypedDict

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel

from src.domain.modules.agents.entity import PolicyCheck
from src.domain.modules.application.service import IApplicationService
from src.domain.modules.case.service import ICaseService
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.service import IStatementService
from src.infra.agent.specialists.facts import CaseServices, allowed_numbers, dumps
from src.infra.agent.specialists.structured import MAX_RETRIES, UnsafePayloadError, ask, build_messages
from src.infra.observability.tracing import NO_TRACING, Tracing

log = logging.getLogger("los.agent")


@dataclass(frozen=True, slots=True)
class SpecialistDeps:
    services: CaseServices
    model: BaseChatModel | None  # None: no API key → code fallback only


class SpecialistState(TypedDict, total=False):
    application_id: int
    kind: str | None  # Evidence Analyst: "zms" | "khur" | "statement"
    facts: Any  # what `load` gathered (CaseFacts or a source-specific bundle)
    payload: str  # model-safe JSON (no register, no protected attributes)
    allowed: set[float]  # numbers the model may cite
    draft: Any  # the schema instance, or None when the answer did not parse
    problems: list[str]
    retries: int
    result: Any  # the domain entity
    policy: PolicyCheck | None


def loaded(facts: Any, payload: dict[str, Any]) -> SpecialistState:
    """What every `load` returns: the facts, their model-safe JSON and the numbers the model may cite."""
    return {"facts": facts, "payload": dumps(payload), "allowed": allowed_numbers(payload)}


class Specialist[D: BaseModel](ABC):
    name: str
    schema: type[D]
    system: str

    @abstractmethod
    async def load(self, state: SpecialistState, services: CaseServices) -> SpecialistState:
        """Must set facts, payload and allowed."""

    @abstractmethod
    def validate(self, draft: D, state: SpecialistState) -> list[str]:
        """Reasons the draft can't be used as is (fed back to the model on the retry)."""

    @abstractmethod
    def finish(self, draft: D | None, state: SpecialistState) -> Any:
        """The domain entity: the draft's valid parts, code fallback for the rest."""

    def guard(self, state: SpecialistState) -> SpecialistState | None:
        """Optional Policy Guard step after finish; None: the graph has no guard node."""
        return None


def build_graph(
    spec: Specialist[Any], *, context_schema: type[SpecialistDeps] = SpecialistDeps
) -> CompiledStateGraph[Any, Any, Any, Any]:
    """`context_schema` is only changed by src/studio.py (a context LangGraph Studio can build by itself)."""
    async def load(state: SpecialistState, runtime: Runtime[SpecialistDeps]) -> SpecialistState:
        return {**(await spec.load(state, runtime.context.services)), "problems": [], "retries": 0}

    async def analyze(state: SpecialistState, runtime: Runtime[SpecialistDeps]) -> SpecialistState:
        model = runtime.context.model
        no_draft: SpecialistState = {"draft": None, "problems": [], "retries": MAX_RETRIES}  # → finish, no retry
        if model is None:
            return no_draft
        messages = build_messages(spec.system, state["payload"], state.get("problems") or None)
        try:
            draft, error = await ask(model, spec.schema, messages)
        except UnsafePayloadError:
            raise  # a bug, never hidden behind the fallback
        except Exception as e:  # network, auth, rate limit, timeout: the code texts are always valid
            log.warning("%s model call failed, using the code fallback: %s", spec.name, type(e).__name__)
            return no_draft
        return {"draft": draft, "problems": [error] if error else []}

    def validate(state: SpecialistState) -> SpecialistState:
        draft = state.get("draft")
        problems = state.get("problems", []) if draft is None else spec.validate(draft, state)
        retries = state.get("retries", 0)
        if problems and retries < MAX_RETRIES:
            return {"problems": problems, "retries": retries + 1}
        return {"problems": problems, "result": spec.finish(draft, state)}

    def after_validate(state: SpecialistState) -> str:
        if state.get("result") is None:
            return "analyze"
        return "guard" if has_guard else END

    def guard(state: SpecialistState) -> SpecialistState:
        return spec.guard(state) or {}

    has_guard = type(spec).guard is not Specialist.guard
    g = StateGraph(SpecialistState, context_schema=context_schema)
    g.add_node("load", load)
    g.add_node("analyze", analyze)
    g.add_node("validate", validate)
    g.add_edge(START, "load")
    g.add_edge("load", "analyze")
    g.add_edge("analyze", "validate")
    if has_guard:
        g.add_node("guard", guard)
        g.add_edge("guard", END)
    g.add_conditional_edges("validate", after_validate)
    return g.compile(name=spec.name)


class SpecialistAgent:
    """Base of the three specialist services: holds the graph's runtime context (services + model) and runs it."""

    graph: ClassVar[CompiledStateGraph[Any, Any, Any, Any]]
    run_name: ClassVar[str]  # the trace name; nested under the chat turn when called from an Orchestrator tool

    def __init__(
        self,
        model: BaseChatModel | None,
        applications: IApplicationService,
        cases: ICaseService,
        statements: IStatementService,
        scoring: IScoringService,
        tracing: Tracing = NO_TRACING,
    ) -> None:
        self._tracing = tracing
        self._deps = SpecialistDeps(
            services=CaseServices(applications=applications, cases=cases, statements=statements, scoring=scoring),
            model=model,
        )

    async def _run(self, application_id: int, **inputs: Any) -> dict[str, Any]:
        """The graph's final state for one application (`inputs`: extra state keys, e.g. the evidence kind)."""
        state = {"application_id": application_id, **inputs}
        config = self._tracing.config(self.run_name, tags=["specialist"], metadata=state)
        out: dict[str, Any] = await self.graph.ainvoke(state, config, context=self._deps)
        return out
