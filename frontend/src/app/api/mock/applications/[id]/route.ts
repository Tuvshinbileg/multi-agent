// Mock of FastAPI's GET /api/applications/{id} → 200 ApplicationDetail (register_masked only, phone masked),
// 404 { error } when there is no such application, 422 { errors: { application_id } } when the id isn't an integer.
import { getApplicationDetail } from "@/lib/mock/applications";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const raw = (await params).id;
  if (!/^-?\d+$/.test(raw)) {
    return Response.json(
      { errors: { application_id: "Input should be a valid integer, unable to parse string as an integer" } },
      { status: 422 },
    );
  }
  const detail = getApplicationDetail(Number(raw));
  if (!detail) return Response.json({ error: "not found" }, { status: 404 });
  return Response.json(detail);
}
