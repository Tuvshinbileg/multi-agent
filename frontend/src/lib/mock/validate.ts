// Mirrors the planned Pydantic validation so the form's error display can be tested now.
import {
  AMOUNT_MAX,
  AMOUNT_MIN,
  EMPLOYMENT_TYPES,
  LOAN_TYPES,
  REGISTER_HINT,
  REGISTER_RE,
  TERM_MIN,
  formatMNT,
  type ApplicationInput,
  type FieldErrors,
} from "@/lib/los/domain";

const PHONE_RE = /^\d{8}$/;

export function validateApplication(v: Partial<ApplicationInput>): FieldErrors {
  const errors: FieldErrors = {};
  if (!v.last_name?.trim()) errors.last_name = "Овог оруулна уу.";
  if (!v.first_name?.trim()) errors.first_name = "Нэр оруулна уу.";
  if (!REGISTER_RE.test(v.register_no ?? ""))
    errors.register_no = REGISTER_HINT;
  if (!PHONE_RE.test(v.phone ?? "")) errors.phone = "Утасны дугаар 8 оронтой байна.";
  if (!v.employment_type || !(v.employment_type in EMPLOYMENT_TYPES))
    errors.employment_type = "Ажил эрхлэлтээ сонгоно уу.";
  if (v.monthly_income == null || v.monthly_income <= 0)
    errors.monthly_income = "Сарын орлого 0-ээс их байна.";
  const loanType = v.loan_type && v.loan_type in LOAN_TYPES ? LOAN_TYPES[v.loan_type] : null;
  if (!loanType) errors.loan_type = "Зээлийн төрлөө сонгоно уу.";
  if (v.amount == null || v.amount < AMOUNT_MIN || v.amount > AMOUNT_MAX)
    errors.amount = `Дүн ${formatMNT(AMOUNT_MIN)} – ${formatMNT(AMOUNT_MAX)} хооронд байна.`;
  const maxTerm = loanType?.maxTerm ?? 360;
  if (v.term_months == null || !Number.isInteger(v.term_months) || v.term_months < TERM_MIN || v.term_months > maxTerm)
    errors.term_months = `Хугацаа ${TERM_MIN}–${maxTerm} сар байна.`;
  return errors;
}
