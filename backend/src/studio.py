"""LangGraph Studio entry point (dev only): uv run langgraph dev --port 2024

Studio talks to the LangGraph dev server, not to the FastAPI app. The server brings its own persistence, so the
graphs are compiled here without our checkpointer. In the real app each run gets its services (and model) as
runtime context from ChatService / SpecialistAgent; Studio cannot send those, so every graph here uses a context
schema whose defaults come from the Container.

One Studio graph per agent (langgraph.json): orchestrator, credit_analyst, evidence_analyst,
clarification_drafter.

Messages typed in Studio do not go through ChatService: no register masking, no "(Идэвхтэй кейс: #id)" parsing.
To scope the orchestrator to a case set `case_id` in the assistant's context. Never type a real register here.
"""

import os
from dataclasses import dataclass, field

from langchain_core.language_models import BaseChatModel

from src.config.dependency import Container
from src.infra.adapters.llm.factory import load_system_prompt
from src.infra.agent.context import AgentContext, AgentServices, AgentSpecialists
from src.infra.agent.graphs.orchestrator import build_orchestrator_graph
from src.infra.agent.specialists.clarification_drafter import ClarificationSpecialist
from src.infra.agent.specialists.credit_analyst import CreditSpecialist
from src.infra.agent.specialists.evidence_analyst import EvidenceSpecialist
from src.infra.agent.specialists.facts import CaseServices
from src.infra.agent.specialists.graph import SpecialistDeps, build_graph

container = Container()
settings = container.settings()
# Same guard as src.main: tracing to LangSmith only when our setting says so.
os.environ["LANGSMITH_TRACING"] = "true" if settings.LANGSMITH_TRACING else "false"

chat_model = container.chat_model()
if chat_model is None:
    raise RuntimeError("LLM_API_KEY is missing or empty: the orchestrator has no chat model")


def _agent_services() -> AgentServices:
    c = container
    return AgentServices(
        applications=c.application_service(),
        cases=c.case_service(),
        scoring=c.scoring_service(),
        statements=c.statement_service(),
        portfolio=c.portfolio_service(),
        specialists=AgentSpecialists(
            credit=c.credit_analyst(),
            evidence=c.evidence_analyst(),
            clarification=c.clarification_drafter(),
            policy=c.policy_guard(),
        ),
    )


def _case_services() -> CaseServices:
    c = container
    return CaseServices(
        applications=c.application_service(),
        cases=c.case_service(),
        statements=c.statement_service(),
        scoring=c.scoring_service(),
    )


@dataclass(frozen=True, slots=True)
class StudioAgentContext(AgentContext):
    services: AgentServices = field(default_factory=_agent_services)  # fresh services per run


@dataclass(frozen=True, slots=True)
class AnalystDeps(SpecialistDeps):
    services: CaseServices = field(default_factory=_case_services)
    model: BaseChatModel | None = field(default_factory=container.analyst_model)


@dataclass(frozen=True, slots=True)
class LightDeps(SpecialistDeps):
    services: CaseServices = field(default_factory=_case_services)
    model: BaseChatModel | None = field(default_factory=container.light_model)


# The model node is named after the agent here ("agent" in the app, which chat streaming filters on).
orchestrator = build_orchestrator_graph(
    chat_model,
    load_system_prompt(),
    max_tool_rounds=settings.AGENT_MAX_TOOL_ROUNDS,
    context_schema=StudioAgentContext,
    agent_node="orchestrator",
)
credit_analyst = build_graph(CreditSpecialist(), context_schema=AnalystDeps)
evidence_analyst = build_graph(EvidenceSpecialist(), context_schema=LightDeps)
clarification_drafter = build_graph(ClarificationSpecialist(), context_schema=LightDeps)
