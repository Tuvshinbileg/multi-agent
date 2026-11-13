// Mock of FastAPI's GET /api/portfolio?months=6 (1..24) → 200 Portfolio { months, disbursed_mln, counts, npl_pct },
// the last N months on record, oldest first; 422 { errors: { months } } when out of range.
import { getPortfolio, parseMonths } from "@/lib/mock/applications";

export async function GET(req: Request) {
  const parsed = parseMonths(new URL(req.url).searchParams.get("months"));
  if ("errors" in parsed) return Response.json({ errors: parsed.errors }, { status: 422 });
  return Response.json(getPortfolio(parsed.months));
}
