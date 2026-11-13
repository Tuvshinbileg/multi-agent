// Mock of FastAPI's GET/POST /api/cases/{id}/alerts.
//   GET  → every alert on the case (rule engine, statement flags, agent) with the officer's resolutions
//   POST → records a resolution {alert_id, action, reason, at} (audit trail)
import { caseAlerts, saveResolution } from "@/lib/mock/case-records";
import { APPLICATIONS } from "@/lib/mock/data";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(_req: Request, { params }: Ctx) {
  const id = Number((await params).id);
  if (!APPLICATIONS.some((a) => a.id === id)) return Response.json({ error: "not found" }, { status: 404 });
  return Response.json(caseAlerts(id));
}

export async function POST(req: Request, { params }: Ctx) {
  const id = Number((await params).id);
  const body = (await req.json()) as { alert_id?: string; action?: string; reason?: string; at?: string };
  if (!body.alert_id || !["acknowledged", "dismissed"].includes(body.action ?? "") || !body.reason?.trim())
    return Response.json({ errors: { reason: "Шалтгаан заавал оруулна." } }, { status: 422 });
  saveResolution(id, body.alert_id, {
    action: body.action as "acknowledged" | "dismissed",
    reason: body.reason.trim(),
    at: body.at ?? new Date().toISOString(),
  });
  console.info(`[audit] case #${id} alert ${body.alert_id} → ${body.action}: ${body.reason}`);
  return Response.json({ ok: true });
}
