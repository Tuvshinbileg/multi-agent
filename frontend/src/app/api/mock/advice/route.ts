// Mock of FastAPI's POST /api/advice: AdviceRequest → Advice.
// The real backend asks the LLM for this shape; the mock uses rules so the panel can be demoed offline.
import type { AdviceRequest } from "@/lib/los/domain";
import { mockAdvice } from "@/lib/mock/advice";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function POST(req: Request) {
  const body = (await req.json()) as Partial<AdviceRequest>;
  if (!body.kind || !["zms", "khur", "statement"].includes(body.kind) || !body.data) {
    return Response.json({ errors: { kind: "Буруу хүсэлт." } }, { status: 422 });
  }
  await sleep(1400); // model latency, so the panel's loading card is visible
  return Response.json(mockAdvice(body as AdviceRequest));
}
