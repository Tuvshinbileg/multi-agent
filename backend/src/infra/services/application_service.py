import re
from collections.abc import Callable
from datetime import UTC, date, datetime

from src.domain.modules.applicant.entity import Applicant
from src.domain.modules.application.entity import Application, ApplicationFilter, ApplicationSummary
from src.domain.modules.application.exceptions import ApplicationNotFoundError
from src.domain.modules.application.service import ApplicationDetail, ApplicationInput, IApplicationService
from src.domain.modules.case.entity import AuditEntry, CaseProgress, ProgressEvent
from src.domain.modules.scoring.service import IScoringService
from src.domain.shared.codes import AMOUNT_MAX, AMOUNT_MIN, EMPLOYMENT_TYPES, LOAN_TYPES, TERM_MIN
from src.domain.shared.exceptions import ValidationError
from src.domain.shared.register import REGISTER_HINT, IRegisterCipher, RegisterNo
from src.domain.shared.unit_of_work import IUnitOfWork

PHONE_RE = re.compile(r"^\d{8}$")
# Without a loan type the form can't know the product's limit, so it states the widest one (mortgage):
# the same message as the frontend's validate.ts and the applications_create_422 fixture.
TERM_MAX_ANY = max(int(t["max_term"]) for t in LOAN_TYPES.values())


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate_input(v: ApplicationInput) -> dict[str, str]:
    """LoanApplicationForm rules (frontend/src/lib/mock/validate.ts), field by field, messages as in the mock.

    Tolerates missing values at runtime: the form sends "" / null for empty fields.
    """
    errors: dict[str, str] = {}
    if not (v.last_name or "").strip():
        errors["last_name"] = "Овог оруулна уу."
    if not (v.first_name or "").strip():
        errors["first_name"] = "Нэр оруулна уу."
    try:
        RegisterNo.parse(v.register_no or "")
    except ValidationError:
        errors["register_no"] = REGISTER_HINT
    if not PHONE_RE.match((v.phone or "").strip()):
        errors["phone"] = "Утасны дугаар 8 оронтой байна."
    if v.employment_type not in EMPLOYMENT_TYPES:
        errors["employment_type"] = "Ажил эрхлэлтээ сонгоно уу."
    if not _is_int(v.monthly_income) or v.monthly_income <= 0:
        errors["monthly_income"] = "Сарын орлого 0-ээс их байна."
    loan = LOAN_TYPES.get(v.loan_type) if isinstance(v.loan_type, str) else None
    if loan is None:
        errors["loan_type"] = "Зээлийн төрлөө сонгоно уу."
    if not _is_int(v.amount) or not AMOUNT_MIN <= v.amount <= AMOUNT_MAX:
        errors["amount"] = f"Дүн {AMOUNT_MIN:,}₮ – {AMOUNT_MAX:,}₮ хооронд байна."
    max_term = int(loan["max_term"]) if loan else TERM_MAX_ANY
    if not _is_int(v.term_months) or not TERM_MIN <= v.term_months <= max_term:
        errors["term_months"] = f"Хугацаа {TERM_MIN}–{max_term} сар байна."
    return errors


class ApplicationService(IApplicationService):
    def __init__(
        self,
        uow: IUnitOfWork,
        register_cipher: IRegisterCipher,
        scoring: IScoringService,
        today: Callable[[], date] = date.today,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self._uow = uow
        self._cipher = register_cipher
        self._scoring = scoring
        self._today = today
        self._now = now

    async def submit(self, data: ApplicationInput) -> Application:
        errors = validate_input(data)
        if errors:
            raise ValidationError(errors)
        register = RegisterNo.parse(data.register_no)
        today = self._today()
        async with self._uow as uow:
            reg_hash = self._cipher.lookup_hash(register)
            applicant = await uow.applicants.get_by_register_hash(reg_hash)
            if applicant is None:
                applicant = await uow.applicants.create(
                    Applicant(
                        id=None,
                        last_name=data.last_name.strip(),
                        first_name=data.first_name.strip(),
                        register_masked=register.masked,
                        phone=data.phone.strip(),
                        employment_type=data.employment_type,
                        monthly_income=data.monthly_income,
                        customer_since=today,
                    ),
                    register_token=self._cipher.encrypt(register),
                    register_hash=reg_hash,
                )
            else:  # returning customer: the form carries the current contact and income
                applicant.last_name = data.last_name.strip()
                applicant.first_name = data.first_name.strip()
                applicant.phone = data.phone.strip()
                applicant.employment_type = data.employment_type
                applicant.monthly_income = data.monthly_income
                applicant = await uow.applicants.update(applicant)
            assert applicant.id is not None
            application = Application(
                id=None,
                applicant_id=applicant.id,
                loan_type=data.loan_type,
                amount=data.amount,
                term_months=data.term_months,
                status="new",
                submitted_at=today,
                employment_type=data.employment_type,
                monthly_income=data.monthly_income,
            )
            application.validate()
            application = await uow.applications.create(application)
            assert application.id is not None
            await uow.progress.save(
                CaseProgress(
                    application_id=application.id,
                    current_step="data_fetch",
                    state="active",
                    events=[ProgressEvent(step="received", date=today.isoformat())],
                )
            )
            # Rule-engine alerts from what is known at submission (credit history, DTI, term, tenure).
            await uow.alerts.add_many(application.id, self._scoring.rule_alerts(application, applicant))
            await uow.audit.add(
                AuditEntry(
                    application_id=application.id,
                    action="application.submitted",
                    at=self._now(),
                    data={"loan_type": data.loan_type, "amount": data.amount, "term_months": data.term_months},
                )
            )
            await uow.commit()
        return application

    async def get(self, application_id: int) -> ApplicationDetail:
        async with self._uow as uow:
            application = await uow.applications.get(application_id)
            applicant = await uow.applicants.get(application.applicant_id) if application else None
        if application is None or applicant is None:
            raise ApplicationNotFoundError("not found")
        return ApplicationDetail(application=application, applicant=applicant)

    async def search(self, flt: ApplicationFilter) -> list[ApplicationSummary]:
        async with self._uow as uow:
            return await uow.applications.search(flt)
