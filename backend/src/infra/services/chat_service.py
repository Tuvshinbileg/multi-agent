"""IChatAgent: one chat turn through orchestrator_graph, streamed as ChatEvents."""

import logging
from collections.abc import AsyncIterator

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from src.domain.modules.agents.service import (
    IClarificationDrafter,
    ICreditAnalyst,
    IEvidenceAnalyst,
    IPolicyGuard,
)
from src.domain.modules.application.service import IApplicationService, IPortfolioService
from src.domain.modules.case.service import ICaseService
from src.domain.modules.chat.entity import ChatEvent, ErrorEvent
from src.domain.modules.chat.service import IChatAgent
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.service import IStatementService
from src.infra.adapters.llm.factory import MODEL_NOT_CONFIGURED
from src.infra.agent.context import AgentContext, AgentServices, AgentSpecialists, parse_turn
from src.infra.agent.pii import scrub_text
from src.infra.agent.runtime import Orchestrator
from src.infra.agent.streaming import ERROR_MESSAGE, STREAM_MODES, chat_events
from src.infra.observability.tracing import NO_TRACING, Tracing

log = logging.getLogger("los.agent")


class ChatService(IChatAgent):
    """Per request (Container Factory): the request's services go to the graph as runtime context."""

    def __init__(
        self,
        orchestrator: Orchestrator,
        application_service: IApplicationService,
        case_service: ICaseService,
        scoring_service: IScoringService,
        statement_service: IStatementService,
        portfolio_service: IPortfolioService,
        *,
        credit_analyst: ICreditAnalyst | None = None,
        evidence_analyst: IEvidenceAnalyst | None = None,
        clarification_drafter: IClarificationDrafter | None = None,
        policy_guard: IPolicyGuard | None = None,
        tracing: Tracing = NO_TRACING,
    ) -> None:
        self._orchestrator = orchestrator
        self._tracing = tracing
        agents = None
        if credit_analyst and evidence_analyst and clarification_drafter and policy_guard:
            agents = AgentSpecialists(
                credit=credit_analyst,
                evidence=evidence_analyst,
                clarification=clarification_drafter,
                policy=policy_guard,
            )
        self._services = AgentServices(
            applications=application_service,
            cases=case_service,
            scoring=scoring_service,
            statements=statement_service,
            portfolio=portfolio_service,
            specialists=agents,
        )

    async def stream(self, thread_id: str, message: str) -> AsyncIterator[ChatEvent]:
        if not self._orchestrator.configured:
            log.warning("chat model not configured (LLM_API_KEY is missing or empty)")
            yield ErrorEvent(message=MODEL_NOT_CONFIGURED)
            return
        turn = parse_turn(message)
        context = AgentContext(
            services=self._services, case_id=turn.case_id, decision=turn.decision, render_retry=turn.render_retry
        )
        try:
            graph = await self._orchestrator.graph()
        except Exception:
            log.exception("orchestrator graph unavailable (checkpointer)")
            yield ErrorEvent(message=ERROR_MESSAGE)
            return
        config: RunnableConfig = {
            **self._tracing.config(
                "chat_turn", session_id=thread_id, tags=["chat"], metadata={"case_id": turn.case_id}
            ),
            "configurable": {"thread_id": thread_id},
            "recursion_limit": self._orchestrator.recursion_limit,
        }
        # A register typed into the chat is masked before it is checkpointed or sent to the model.
        state = {"messages": [HumanMessage(content=scrub_text(message))], "case_id": turn.case_id}
        raw = graph.astream(state, config, context=context, stream_mode=STREAM_MODES, subgraphs=True)  # type: ignore[arg-type]
        async for event in chat_events(raw, live_text=self._orchestrator.live_text):
            yield event
