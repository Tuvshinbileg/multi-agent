// Mock of FastAPI's POST /api/applications and GET /api/applications.
// POST: 201 → CreatedApplication, 422 → { errors: { field: message } } (the contract FastAPI will follow).
// GET ?status&loan_type (repeatable) &q (name or "#id") &week ("current" | YYYY-MM-DD) &limit (1..500, 100) &offset
//   → 200 ApplicationList { items: [{id, loan_type, amount, term_months, status, submitted_at, applicant}], total },
//   newest first; 422 { errors } on a bad param. The mock's "current" week is the demo week (data.ts WEEK_START).
import type { ApplicationInput, CreatedApplication, LoanType } from "@/lib/los/domain";
import { parseApplicationQuery, searchApplications } from "@/lib/mock/applications";
import { validateApplication } from "@/lib/mock/validate";

let nextId = 1121;

export async function POST(req: Request) {
  const values = (await req.json()) as Partial<ApplicationInput>;
  const errors = validateApplication(values);
  if (Object.keys(errors).length > 0) {
    return Response.json({ errors }, { status: 422 });
  }
  const created: CreatedApplication = {
    id: nextId++,
    loan_type: values.loan_type as LoanType,
    amount: values.amount!,
    term_months: values.term_months!,
    status: "new",
  };
  return Response.json(created, { status: 201 });
}

export async function GET(req: Request) {
  const parsed = parseApplicationQuery(new URL(req.url).searchParams);
  if ("errors" in parsed) return Response.json({ errors: parsed.errors }, { status: 422 });
  return Response.json(searchApplications(parsed.query));
}
