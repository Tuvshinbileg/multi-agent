"""FastAPI entry point: uv run uvicorn src.main:app --reload --port 8100"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.middlewares.error_handler import install_error_handlers
from src.api.path import (
    advice,
    applicants,
    applications,
    cases,
    chat,
    health,
    info,
    portfolio,
    statements,
)
from src.config.dependency import Container


def create_app(container: Container | None = None) -> FastAPI:
    container = container or Container()
    settings = container.settings()
    # LangChain reads tracing from the environment; force our setting so a stray shell export can't leak data.
    os.environ["LANGSMITH_TRACING"] = "true" if settings.LANGSMITH_TRACING else "false"

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await container.orchestrator().aclose()
        container.tracing().shutdown()
        await container.database().dispose()

    app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG, lifespan=lifespan)
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    for module in (health, applications, applicants, cases, info, statements, advice, portfolio, chat):
        app.include_router(module.router, prefix=settings.API_PREFIX)
    return app


app = create_app()
