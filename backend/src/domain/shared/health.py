from abc import ABC, abstractmethod


class IDatabaseProbe(ABC):
    """Lets the API check the database without knowing the engine (health endpoint)."""

    @abstractmethod
    async def ping(self) -> bool: ...
