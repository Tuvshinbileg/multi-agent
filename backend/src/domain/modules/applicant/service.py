from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import ApplicationSummary


@dataclass(kw_only=True, slots=True)
class ApplicantLookup:
    applicant: Applicant
    applications: list[ApplicationSummary]


class IApplicantService(ABC):
    @abstractmethod
    async def lookup(self, register_no: str) -> ApplicantLookup:
        """Officer typed a register in LoanLookup. Raises ValidationError / NotFoundError."""
