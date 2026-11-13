from src.domain.shared.exceptions import NotFoundError


class InfoNotFoundError(NotFoundError):
    """The source has no record for this register."""
