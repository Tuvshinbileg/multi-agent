// Mock of FastAPI's GET /api/cases/{id}/progress: where the case is in the review flow.
import { getProgress } from "@/lib/mock/progress";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const { id } = await params;
  const progress = getProgress(Number(id));
  if (!progress) return Response.json({ error: "not found" }, { status: 404 });
  return Response.json(progress);
}
