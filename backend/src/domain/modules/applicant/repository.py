from abc import ABC, abstractmethod

from src.domain.modules.applicant.entity import Applicant


class IApplicantRepository(ABC):
    @abstractmethod
    async def get(self, applicant_id: int) -> Applicant | None: ...

    @abstractmethod
    async def get_by_register_hash(self, register_hash: str) -> Applicant | None: ...

    @abstractmethod
    async def create(self, applicant: Applicant, *, register_token: str, register_hash: str) -> Applicant:
        """register_token: IRegisterCipher.encrypt(...); register_hash: IRegisterCipher.lookup_hash(...)."""

    @abstractmethod
    async def update(self, applicant: Applicant) -> Applicant: ...

    @abstractmethod
    async def get_register_token(self, applicant_id: int) -> str | None:
        """The encrypted register, for server-side calls that need it (ЗМС/ХУР). Never leaves infra."""
