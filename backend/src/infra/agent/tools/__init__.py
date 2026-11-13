"""Orchestrator tools (docs/backend-plan.md §5). Names match the mock's `tools: [...]`; the UI shows them.

Each tool takes `application_id` (never a register), reads services from the runtime context (domain
interfaces only), persists side effects through the services, then emits them with get_stream_writer().
"""

from langchain_core.tools import BaseTool

from src.infra.agent.tools.applications import (
    get_applicant_history,
    get_application,
    get_portfolio_stats,
    search_applications,
)
from src.infra.agent.tools.evidence import get_case_info, get_case_statements, get_statement_transactions
from src.infra.agent.tools.scoring import calculate_dti, calculate_score, get_assessment, record_decision
from src.infra.agent.tools.specialists import draft_clarification, run_credit_analysis, run_evidence_analysis

ORCHESTRATOR_TOOLS: list[BaseTool] = [
    search_applications,
    get_application,
    get_applicant_history,
    calculate_score,
    calculate_dti,
    get_case_info,
    get_case_statements,
    get_statement_transactions,
    get_assessment,
    get_portfolio_stats,
    run_credit_analysis,
    run_evidence_analysis,
    draft_clarification,
    record_decision,
]

__all__ = ["ORCHESTRATOR_TOOLS"]
