# mypy: disable-error-code="type-abstract"
# (dependency-injector types instance_of against the interface on purpose)
"""Dependency injection container: interfaces → implementations.

Services not implemented yet stay `providers.Dependency` placeholders typed by their domain interface; any
endpoint that needs one answers 501.
"""

from dependency_injector import containers, providers

from src.config.database import make_database
from src.config.settings import AppSettings, get_settings
from src.domain.modules.agents.service import (
    IAdviceService,
    IClarificationDrafter,
    ICreditAnalyst,
    IEvidenceAnalyst,
    IEvidenceFollowUp,
    IPolicyGuard,
)
from src.domain.modules.applicant.service import IApplicantService
from src.domain.modules.application.service import IApplicationService, IPortfolioService
from src.domain.modules.case.service import ICaseService
from src.domain.modules.chat.service import IChatAgent
from src.domain.modules.external_info.service import IInfoService
from src.domain.modules.scoring.scoring_service import ScoringService
from src.domain.modules.scoring.service import IScoringService
from src.domain.modules.statement.service import IStatementService
from src.infra.adapters.khur import make_khur_adapter
from src.infra.adapters.llm.factory import LlmConfig, load_system_prompt, make_chat_model
from src.infra.adapters.statement_parsers import parser_registry
from src.infra.adapters.zms import make_zms_adapter
from src.infra.agent.policy_guard import PolicyGuard
from src.infra.agent.runtime import Orchestrator
from src.infra.agent.specialists import ClarificationDrafter, CreditAnalyst, EvidenceAnalyst
from src.infra.database.alchemist.unit_of_work import SqlAlchemyUnitOfWork
from src.infra.observability.tracing import make_tracing
from src.infra.security.register_cipher import FernetRegisterCipher
from src.infra.services.advice_service import AdviceService
from src.infra.services.applicant_service import ApplicantService
from src.infra.services.application_service import ApplicationService
from src.infra.services.case_service import CaseService
from src.infra.services.chat_service import ChatService
from src.infra.services.evidence_followup import EvidenceFollowUp
from src.infra.services.info_service import InfoService
from src.infra.services.portfolio_service import PortfolioService
from src.infra.services.statement_service import StatementService


def _cipher(settings: AppSettings) -> FernetRegisterCipher:
    return FernetRegisterCipher(
        settings.REGISTER_ENC_KEY.get_secret_value(), settings.REGISTER_HASH_KEY.get_secret_value()
    )


# LLM models: one shared factory; each is None without a key (missing / empty / blank LLM_API_KEY).
def _llm(settings: AppSettings) -> LlmConfig:
    return LlmConfig(
        provider=settings.LLM_PROVIDER,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        reasoning_effort=settings.LLM_REASONING_EFFORT,
    )


def _advice_model(settings: AppSettings):  # type: ignore[no-untyped-def]
    return make_chat_model(
        _llm(settings),
        settings.LIGHT_MODEL,
        temperature=0,
        max_tokens=1500,
        timeout_s=30.0,
        max_retries=1,
    )


def _chat_model(settings: AppSettings):  # type: ignore[no-untyped-def]
    return make_chat_model(_llm(settings), settings.CHAT_MODEL)


def _analyst_model(settings: AppSettings):  # type: ignore[no-untyped-def]
    return make_chat_model(_llm(settings), settings.ANALYST_MODEL, reasoning_effort=settings.ANALYST_REASONING_EFFORT)


def _light_model(settings: AppSettings):  # type: ignore[no-untyped-def]
    return make_chat_model(_llm(settings), settings.LIGHT_MODEL)


def _tracing(settings: AppSettings):  # type: ignore[no-untyped-def]
    secret = settings.LANGFUSE_SECRET_KEY
    return make_tracing(
        enabled=settings.LANGFUSE_ENABLED,
        public_key=settings.LANGFUSE_PUBLIC_KEY,
        secret_key=secret.get_secret_value() if secret else None,
        host=settings.LANGFUSE_HOST,
        environment=settings.APP_ENV,
    )


def _zms(settings: AppSettings):  # type: ignore[no-untyped-def]
    return make_zms_adapter(settings.ZMS_ADAPTER, settings.ZMS_BASE_URL, settings.EXTERNAL_TIMEOUT_S)


def _khur(settings: AppSettings):  # type: ignore[no-untyped-def]
    return make_khur_adapter(settings.KHUR_ADAPTER, settings.KHUR_BASE_URL, settings.EXTERNAL_TIMEOUT_S)


class Container(containers.DeclarativeContainer):
    wiring_config = containers.WiringConfiguration(packages=["src.api.path"])

    settings = providers.Singleton(get_settings)

    # Infrastructure
    database = providers.Singleton(make_database, settings)
    register_cipher = providers.Singleton(_cipher, settings)

    unit_of_work = providers.Factory(SqlAlchemyUnitOfWork, session_factory=database.provided.session_factory)

    # Adapters
    zms_adapter = providers.Singleton(_zms, settings)
    khur_adapter = providers.Singleton(_khur, settings)
    statement_parsers = providers.Singleton(parser_registry)
    advice_chat_model = providers.Singleton(_advice_model, settings)
    chat_model = providers.Singleton(_chat_model, settings)
    analyst_model = providers.Singleton(_analyst_model, settings)
    light_model = providers.Singleton(_light_model, settings)
    tracing = providers.Singleton(_tracing, settings)

    # Services
    scoring_service: providers.Provider[IScoringService] = providers.Singleton(ScoringService)
    application_service: providers.Provider[IApplicationService] = providers.Factory(
        ApplicationService, uow=unit_of_work, register_cipher=register_cipher, scoring=scoring_service
    )
    portfolio_service: providers.Provider[IPortfolioService] = providers.Factory(PortfolioService, uow=unit_of_work)
    case_service: providers.Provider[ICaseService] = providers.Factory(CaseService, uow=unit_of_work)
    applicant_service: providers.Provider[IApplicantService] = providers.Factory(
        ApplicantService, uow=unit_of_work, cipher=register_cipher
    )
    info_service: providers.Provider[IInfoService] = providers.Factory(
        InfoService, uow=unit_of_work, cipher=register_cipher, adapters=providers.List(zms_adapter, khur_adapter)
    )
    advice_service: providers.Provider[IAdviceService] = providers.Factory(
        AdviceService, chat_model=advice_chat_model, tracing=tracing
    )
    statement_service: providers.Provider[IStatementService] = providers.Factory(
        StatementService, uow=unit_of_work, case_service=case_service, parsers=statement_parsers
    )

    # Specialist agents (A7): called by the Orchestrator's tools; they only read, the tools persist.
    credit_analyst: providers.Provider[ICreditAnalyst] = providers.Factory(
        CreditAnalyst,
        model=analyst_model,
        applications=application_service,
        cases=case_service,
        statements=statement_service,
        scoring=scoring_service,
        tracing=tracing,
    )
    evidence_analyst: providers.Provider[IEvidenceAnalyst] = providers.Factory(
        EvidenceAnalyst,
        model=light_model,
        applications=application_service,
        cases=case_service,
        statements=statement_service,
        scoring=scoring_service,
        tracing=tracing,
    )
    # Background: Evidence Analyst after a ЗМС/ХУР pull or statement on a case (fresh analyst + case service per run).
    evidence_followup: providers.Provider[IEvidenceFollowUp] = providers.Factory(
        EvidenceFollowUp, analyst=evidence_analyst.provider, cases=case_service.provider
    )
    clarification_drafter: providers.Provider[IClarificationDrafter] = providers.Factory(
        ClarificationDrafter,
        model=light_model,
        applications=application_service,
        cases=case_service,
        statements=statement_service,
        scoring=scoring_service,
        tracing=tracing,
    )
    policy_guard: providers.Provider[IPolicyGuard] = providers.Factory(
        PolicyGuard,
        applications=application_service,
        cases=case_service,
        statements=statement_service,
        scoring=scoring_service,
    )

    # Chat (Orchestrator)
    orchestrator = providers.Singleton(
        Orchestrator,
        model=chat_model,
        system_prompt=providers.Callable(load_system_prompt),
        max_tool_rounds=settings.provided.AGENT_MAX_TOOL_ROUNDS,
        checkpointer_conn=settings.provided.checkpointer_conn,
    )
    chat_agent: providers.Provider[IChatAgent] = providers.Factory(
        ChatService,
        orchestrator=orchestrator,
        application_service=application_service,
        case_service=case_service,
        scoring_service=scoring_service,
        statement_service=statement_service,
        portfolio_service=portfolio_service,
        credit_analyst=credit_analyst,
        evidence_analyst=evidence_analyst,
        clarification_drafter=clarification_drafter,
        policy_guard=policy_guard,
        tracing=tracing,
    )
