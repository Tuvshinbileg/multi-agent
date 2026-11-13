// Mock of FastAPI's POST /api/chat. Streams the same SSE events the real backend will:
//   {"type":"tool","name":...}  {"type":"alert","alert":{...}}  {"type":"assessment","assessment":{...}}  {"type":"progress","progress":{...}}  {"type":"focus","focus":{...}}  {"type":"text","delta":...}  {"type":"done"}  {"type":"error","message":...}
import { recordDecision, saveAssessment } from "@/lib/mock/assessments";
import { assessmentBasis, saveAgentAlerts } from "@/lib/mock/case-records";
import { saveProgress } from "@/lib/mock/progress";
import { pickReply } from "@/lib/mock/scenarios";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function POST(req: Request) {
  const { message } = (await req.json()) as { message?: string };
  const reply = pickReply(message ?? "");
  // Persist like the backend will, so the case page finds it all after a reload. Agent alerts belong to
  // the evaluated application, else to the case the sidecar is scoped to.
  const caseId = reply.assessment?.application_id ?? Number(message?.match(/Идэвхтэй кейс: #(\d+)/)?.[1]);
  if (caseId && reply.alerts?.length) saveAgentAlerts(caseId, reply.alerts);
  if (reply.assessment) {
    // Stamped after the alerts above, so the evaluation counts its own alert as seen.
    reply.assessment = { ...reply.assessment, ...assessmentBasis(reply.assessment.application_id) };
    saveAssessment(reply.assessment);
  }
  if (reply.recorded && reply.progress) saveProgress(reply.progress);
  const assessment = reply.recorded
    ? recordDecision(reply.recorded.application_id, reply.recorded.decision, reply.recorded.comment)
    : reply.assessment;
  const encoder = new TextEncoder();

  const body = new ReadableStream({
    async start(controller) {
      const send = (event: object) =>
        controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`));
      for (const name of reply.tools) {
        send({ type: "tool", name });
        await sleep(350);
      }
      for (const alert of reply.alerts ?? []) send({ type: "alert", alert });
      if (assessment) send({ type: "assessment", assessment });
      if (reply.progress) send({ type: "progress", progress: reply.progress });
      if (reply.focus) send({ type: "focus", focus: reply.focus });
      // Emit in small chunks to mimic token streaming, so progressive rendering is visible.
      for (let i = 0; i < reply.program.length; i += 24) {
        send({ type: "text", delta: reply.program.slice(i, i + 24) });
        await sleep(12);
      }
      send({ type: "done" });
      controller.close();
    },
  });

  return new Response(body, {
    headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" },
  });
}
