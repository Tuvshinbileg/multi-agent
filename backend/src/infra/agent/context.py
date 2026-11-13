"""Per-turn runtime context of orchestrator_graph (LangGraph `context_schema`).

The graph is compiled once; each request passes its services (domain interfaces only) and what the message
allows: the case scope and, only for a DecisionPanel click, the decision to record.
"""

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any, cast, get_args

from src.domain.modules.agents.service import (
    IClarificationDrafter,
    ICreditAnalyst,
    IEvidenceAnalyst,
    IPolicyGuard,
)
from src.domain.modules.application.service import IApplicationService, IPortfolioService
from src.domain.modules.case.service import ICaseService
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.service import IStatementService
from src.domain.shared.codes import Decision

CASE_SCOPE_RE = re.compile(r"\(Идэвхтэй кейс: #(\d+)\)")
# Chat.tsx toModelMessage(): "User clicked: ...\nForm values: {...}\nContext: {...}" (one JSON object per line).
CONTEXT_RE = re.compile(r"^Context: (\{.*\})\s*$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class DecisionContext:
    """What the officer confirmed in DecisionPanel. record_decision may only write exactly this."""

    application_id: int
    decision: Decision
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class TurnInfo:
    case_id: int | None
    decision: DecisionContext | None
    render_retry: bool


@dataclass(frozen=True, slots=True)
class AgentSpecialists:
    """The specialist agents the Orchestrator calls as tools (agent-as-tool). They only read; tools persist."""

    credit: ICreditAnalyst
    evidence: IEvidenceAnalyst
    clarification: IClarificationDrafter
    policy: IPolicyGuard


@dataclass(frozen=True, slots=True)
class AgentServices:
    applications: IApplicationService
    cases: ICaseService
    scoring: IScoringService
    statements: IStatementService
    portfolio: IPortfolioService
    specialists: AgentSpecialists | None = None  # None: the specialist tools refuse (and no policy check)


@dataclass(frozen=True, slots=True)
class AgentContext:
    services: AgentServices
    case_id: int | None = None
    decision: DecisionContext | None = None
    render_retry: bool = False
    # The request's services share one unit of work (not re-entrant): a turn's tool calls run one at a time.
    tool_lock: asyncio.Lock = field(default_factory=asyncio.Lock, compare=False, repr=False)
    # Results of read-only tools already run this turn (name + args → ToolMessage content). Cleared by any
    # tool that writes, so a read after run_credit_analysis / record_decision is fresh.
    tool_cache: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)


def _context(message: str) -> dict[str, Any] | None:
    m = CONTEXT_RE.search(message)
    if not m:
        return None
    try:
        value = json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _decision(ctx: dict[str, Any] | None) -> DecisionContext | None:
    if not ctx or ctx.get("action") != "record_decision":
        return None
    app_id, decision, comment = ctx.get("application_id"), ctx.get("decision"), ctx.get("comment")
    if not isinstance(app_id, int) or isinstance(app_id, bool) or decision not in get_args(Decision):
        return None
    text = comment.strip() if isinstance(comment, str) else ""
    return DecisionContext(application_id=app_id, decision=cast(Decision, decision), comment=text or None)


def parse_turn(message: str) -> TurnInfo:
    scope = CASE_SCOPE_RE.search(message)
    ctx = _context(message)
    return TurnInfo(
        case_id=int(scope.group(1)) if scope else None,
        decision=_decision(ctx),
        render_retry=bool(ctx and isinstance(ctx.get("render_errors"), list)),
    )
