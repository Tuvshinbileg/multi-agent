// Mock of FastAPI's GET /api/cases/{id}/statements: statements analysed for the case, newest first.
import { getStatements } from "@/lib/mock/case-records";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  return Response.json(getStatements(Number((await params).id)));
}
