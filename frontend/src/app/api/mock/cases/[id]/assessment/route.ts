// Mock of FastAPI's GET /api/cases/{id}/assessment: the case's latest AI evaluation, 404 when none.
import { getAssessment } from "@/lib/mock/assessments";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const { id } = await params;
  const assessment = getAssessment(Number(id));
  if (!assessment) return Response.json({ error: "not found" }, { status: 404 });
  return Response.json(assessment);
}
