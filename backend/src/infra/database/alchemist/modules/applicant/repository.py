from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.applicant.exceptions import ApplicantNotFoundError
from src.domain.modules.applicant.repository import IApplicantRepository
from src.domain.shared.codes import EmploymentType
from src.infra.database.alchemist.models import ApplicantModel


def to_applicant(m: ApplicantModel) -> Applicant:
    return Applicant(
        id=m.id,
        last_name=m.last_name,
        first_name=m.first_name,
        register_masked=m.register_masked,
        phone=m.phone,
        employment_type=cast(EmploymentType, m.employment_type),
        monthly_income=m.monthly_income,
        customer_since=m.customer_since,
        active_loans=m.active_loans,
        overdue_loans=m.overdue_loans,
    )


class ApplicantRepository(IApplicantRepository):
    """Applicants. The encrypted register (register_token) never leaves this class except via get_register_token."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def get(self, applicant_id: int) -> Applicant | None:
        m = await self._session.get(ApplicantModel, applicant_id)
        return to_applicant(m) if m else None

    async def get_by_register_hash(self, register_hash: str) -> Applicant | None:
        m = await self._session.scalar(select(ApplicantModel).where(ApplicantModel.register_hash == register_hash))
        return to_applicant(m) if m else None

    async def create(self, applicant: Applicant, *, register_token: str, register_hash: str) -> Applicant:
        m = ApplicantModel(
            last_name=applicant.last_name,
            first_name=applicant.first_name,
            register_token=register_token,
            register_hash=register_hash,
            register_masked=applicant.register_masked,
            phone=applicant.phone,
            employment_type=applicant.employment_type,
            monthly_income=applicant.monthly_income,
            customer_since=applicant.customer_since,
            active_loans=applicant.active_loans,
            overdue_loans=applicant.overdue_loans,
        )
        if applicant.id is not None:
            m.id = applicant.id
        self._session.add(m)
        await self._session.flush()
        return to_applicant(m)

    async def update(self, applicant: Applicant) -> Applicant:
        m = await self._session.get(ApplicantModel, applicant.id) if applicant.id is not None else None
        if m is None:
            raise ApplicantNotFoundError("not found")
        m.last_name = applicant.last_name
        m.first_name = applicant.first_name
        m.phone = applicant.phone
        m.employment_type = applicant.employment_type
        m.monthly_income = applicant.monthly_income
        m.active_loans = applicant.active_loans
        m.overdue_loans = applicant.overdue_loans
        await self._session.flush()
        return to_applicant(m)

    async def get_register_token(self, applicant_id: int) -> str | None:
        return await self._session.scalar(
            select(ApplicantModel.register_token).where(ApplicantModel.id == applicant_id)
        )
