"""Domain exceptions. The API layer maps them to HTTP (see src/api/middlewares/error_handler.py)."""


class DomainError(Exception):
    """Base for every business-rule failure."""


class NotFoundError(DomainError):
    """The requested record does not exist (→ 404 {"error": ...})."""


class ValidationError(DomainError):
    """Input breaks a business rule (→ 422 {"errors": {field: message}}).

    Messages are user-facing Mongolian text: the frontend shows them under the field.
    """

    def __init__(self, errors: dict[str, str]):
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


class ConflictError(DomainError):
    """The action clashes with the current state (→ 409), e.g. deciding an already decided case."""


class ExternalServiceError(DomainError):
    """ЗМС, ХУР, a bank parser or the LLM failed or timed out (→ 502)."""
