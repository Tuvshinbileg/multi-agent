// Mock of FastAPI's POST /api/cases/{id}/info {source}: pulls ЗМС / ХУР for the case's applicant
// using the register on file, saves it on the case and returns it (InfoFetchResult).
import { INFO_SOURCES, type InfoSource } from "@/lib/los/domain";
import { saveCaseInfo } from "@/lib/mock/case-info";
import { APPLICATIONS } from "@/lib/mock/data";
import { mockInfoFetch } from "@/lib/mock/info-sources";

type Ctx = { params: Promise<{ id: string }> };
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function POST(req: Request, { params }: Ctx) {
  const id = Number((await params).id);
  const { source } = (await req.json()) as { source?: string };
  if (!source || !(source in INFO_SOURCES))
    return Response.json({ errors: { source: "Эх сурвалжаа сонгоно уу." } }, { status: 422 });
  const app = APPLICATIONS.find((a) => a.id === id);
  if (!app) return Response.json({ error: "not found" }, { status: 404 });
  await sleep(600); // external systems are slow; lets the loading state show
  const result = mockInfoFetch(source as InfoSource, app.registerNo);
  if (!result) return Response.json({ error: "not found" }, { status: 404 });
  saveCaseInfo(id, result);
  return Response.json({ ...result, application_id: id });
}
