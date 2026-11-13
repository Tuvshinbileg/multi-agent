// Mock of FastAPI's POST /api/info/fetch (ЗМС, ХУР, ...).
// Body {source, register_no, application_id?}; saved on the case when the register is its applicant's.
// 200 → InfoFetchResult, 404 → not found, 422 → { errors: { source | register_no } }.
import { INFO_SOURCES, REGISTER_HINT, REGISTER_RE, type InfoSource } from "@/lib/los/domain";
import { saveCaseInfo } from "@/lib/mock/case-info";
import { APPLICATIONS } from "@/lib/mock/data";
import { mockInfoFetch } from "@/lib/mock/info-sources";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function POST(req: Request) {
  const { source, register_no, application_id } = (await req.json()) as {
    source?: string;
    register_no?: string;
    application_id?: number;
  };
  if (!source || !(source in INFO_SOURCES)) {
    return Response.json({ errors: { source: "Эх сурвалжаа сонгоно уу." } }, { status: 422 });
  }
  const registerNo = (register_no ?? "").trim().toUpperCase();
  if (!REGISTER_RE.test(registerNo)) {
    return Response.json({ errors: { register_no: REGISTER_HINT } }, { status: 422 });
  }
  await sleep(600); // external systems are slow; lets the loading state show
  const result = mockInfoFetch(source as InfoSource, registerNo);
  if (!result) return Response.json({ error: "not found" }, { status: 404 });
  // Pulled from inside a case for that case's applicant: keep it on the case too.
  const app = APPLICATIONS.find((a) => a.id === application_id);
  if (app && app.registerNo === registerNo) {
    saveCaseInfo(app.id, result);
    return Response.json({ ...result, application_id: app.id });
  }
  return Response.json(result);
}
