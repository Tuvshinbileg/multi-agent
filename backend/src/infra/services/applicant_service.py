from src.domain.modules.applicant.exceptions import ApplicantNotFoundError
from src.domain.modules.applicant.service import ApplicantLookup, IApplicantService
from src.domain.shared.register import IRegisterCipher, RegisterNo
from src.domain.shared.unit_of_work import IUnitOfWork


class ApplicantService(IApplicantService):
    """LoanLookup: the officer types a register; we find the applicant by its keyed hash (no decryption)."""

    def __init__(self, uow: IUnitOfWork, cipher: IRegisterCipher):
        self._uow = uow
        self._cipher = cipher

    async def lookup(self, register_no: str) -> ApplicantLookup:
        register = RegisterNo.parse(register_no)  # ValidationError {register_no: REGISTER_HINT}
        register_hash = self._cipher.lookup_hash(register)
        async with self._uow as uow:
            applicant = await uow.applicants.get_by_register_hash(register_hash)
            if applicant is None or applicant.id is None:
                raise ApplicantNotFoundError("not found")
            applications = await uow.applications.list_for_applicant(applicant.id)
        if not applications:  # the mock answers 404 for a register with no applications
            raise ApplicantNotFoundError("not found")
        return ApplicantLookup(applicant=applicant, applications=applications)
