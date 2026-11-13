// Mock of FastAPI's GET /api/cases/{id}/applicant: the applicant's other applications (looked up by
// register server-side) and the ЗМС / ХУР data saved on the case.
import { getCaseInfo } from "@/lib/mock/case-info";
import { APPLICATIONS, findByRegister } from "@/lib/mock/data";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const id = Number((await params).id);
  const app = APPLICATIONS.find((a) => a.id === id);
  if (!app) return Response.json({ error: "not found" }, { status: 404 });
  const history = findByRegister(app.registerNo)
    .filter((a) => a.id !== id)
    .map((a) => ({
      id: a.id,
      loan_type: a.loanType,
      amount: a.amount,
      term_months: a.termMonths,
      status: a.status,
      submitted_at: a.submittedAt,
    }));
  return Response.json({ application_id: id, history, info: getCaseInfo(id) });
}
