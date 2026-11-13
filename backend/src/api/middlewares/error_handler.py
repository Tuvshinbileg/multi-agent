"""Domain exceptions → the frontend's error contract.

404 {"error": msg} · 409 {"error": msg} · 422 {"errors": {field: msg}} · 502 {"error": msg} · 501 while a service
is still a Phase 0 placeholder.
"""

import logging

from dependency_injector.errors import Error as DIError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.domain.shared.exceptions import (
    ConflictError,
    DomainError,
    ExternalServiceError,
    NotFoundError,
    ValidationError,
)

log = logging.getLogger("los.api")


def _field(loc: tuple[int | str, ...]) -> str:
    """("body", "amount") → "amount"; a whole-body error → "_form" (the form-level slot)."""
    parts = [str(p) for p in loc if p not in ("body", "query", "path")]
    return parts[0] if parts else "_form"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors: dict[str, str] = {}
        for err in exc.errors():
            errors.setdefault(_field(tuple(err.get("loc", ()))), str(err.get("msg", "Буруу утга.")))
        return JSONResponse({"errors": errors}, status_code=422)

    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        if isinstance(exc, ValidationError):
            return JSONResponse({"errors": exc.errors}, status_code=422)
        if isinstance(exc, NotFoundError):
            return JSONResponse({"error": str(exc) or "not found"}, status_code=404)
        if isinstance(exc, ConflictError):
            return JSONResponse({"error": str(exc)}, status_code=409)
        if isinstance(exc, ExternalServiceError):
            log.warning("external service failed: %s", exc)
            return JSONResponse({"error": "Гадаад системээс хариу ирсэнгүй. Дахин оролдоно уу."}, status_code=502)
        log.exception("unhandled domain error")
        return JSONResponse({"error": "Дотоод алдаа."}, status_code=500)

    @app.exception_handler(DIError)
    async def _not_wired(_: Request, exc: DIError) -> JSONResponse:
        # A service whose implementation hasn't been registered in the Container yet (Phase 1 work).
        log.warning("service not wired: %s", exc)
        return JSONResponse({"error": "Not implemented yet."}, status_code=501)
