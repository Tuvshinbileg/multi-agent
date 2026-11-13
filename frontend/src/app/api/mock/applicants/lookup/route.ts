// Mock of FastAPI's POST /api/applicants/lookup.
// 200 → ApplicantLookup, 404 → not found, 422 → { errors: { register_no } }.
import { REGISTER_HINT, REGISTER_RE, type ApplicantLookup } from "@/lib/los/domain";
import { findByRegister } from "@/lib/mock/data";

export async function POST(req: Request) {
  const { register_no } = (await req.json()) as { register_no?: string };
  const registerNo = (register_no ?? "").trim().toUpperCase();
  if (!REGISTER_RE.test(registerNo)) {
    return Response.json({ errors: { register_no: REGISTER_HINT } }, { status: 422 });
  }
  const apps = findByRegister(registerNo);
  if (apps.length === 0) return Response.json({ error: "not found" }, { status: 404 });

  const latest = apps[0];
  const body: ApplicantLookup = {
    applicant: {
      full_name: latest.applicant,
      register_masked: latest.registerMasked,
      phone: latest.phone,
      employment_type: latest.employmentType,
      monthly_income: latest.monthlyIncome,
      customer_since: latest.customerSince,
      active_loans: latest.activeLoans,
      overdue_loans: latest.overdueLoans,
    },
    applications: apps.map((a) => ({
      id: a.id,
      loan_type: a.loanType,
      amount: a.amount,
      term_months: a.termMonths,
      status: a.status,
      submitted_at: a.submittedAt,
    })),
  };
  return Response.json(body);
}
