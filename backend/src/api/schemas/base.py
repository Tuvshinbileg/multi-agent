from pydantic import BaseModel, ConfigDict


class Schema(BaseModel):
    """Base DTO. extra="forbid" keeps the backend from drifting from the frontend contract (domain.ts)."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)


class ErrorResponse(Schema):
    error: str


class FieldErrorsResponse(Schema):
    errors: dict[str, str]
