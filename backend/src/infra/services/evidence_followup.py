"""Evidence Analyst in the background after a ЗМС/ХУР pull or a statement saved on a case (docs/agent-design.md §3).

Scheduled by the routers with FastAPI BackgroundTasks, so it runs after the response is sent. Each run builds its
own analyst and case service (fresh units of work): nothing is shared with the request that triggered it. Without
an LLM key the analyst falls back to code texts, and its alerts are still raised. Failures are logged by type only
(no register, no message text) and never reach the request.
"""

import logging
from collections.abc import Callable

from src.domain.modules.agents.service import IEvidenceAnalyst, IEvidenceFollowUp
from src.domain.modules.case.service import ICaseService
from src.domain.shared.codes import AdviceKind

log = logging.getLogger("los.agent")


class EvidenceFollowUp(IEvidenceFollowUp):
    def __init__(self, analyst: Callable[[], IEvidenceAnalyst], cases: Callable[[], ICaseService]) -> None:
        self._analyst = analyst
        self._cases = cases

    async def run(self, application_id: int, kind: AdviceKind) -> None:
        try:
            findings = await self._analyst().analyze(kind, application_id)
            changed = await self._cases().raise_alerts(application_id, findings.alerts) if findings.alerts else []
        except Exception as e:
            log.warning(
                "evidence follow-up failed kind=%s application_id=%s: %s", kind, application_id, type(e).__name__
            )
            return
        log.info(
            "evidence follow-up kind=%s application_id=%s alerts=%d changed=%d",
            kind,
            application_id,
            len(findings.alerts),
            len(changed),
        )
