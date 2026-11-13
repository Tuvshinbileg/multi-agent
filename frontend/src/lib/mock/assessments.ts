// In-memory store behind the mock GET /api/cases/{id}/assessment. Replaced by Postgres later.
import type { CaseAssessment, Decision } from "@/lib/los/domain";
import { APPLICATIONS, mockScore, type MockApplication } from "./data";

/** What calculate_score + the agent's note amount to for a fixture application. */
export function mockAssessment(a: MockApplication, generatedAt = new Date().toISOString()): CaseAssessment {
  const sc = mockScore(a);
  const summary =
    sc.recommendation === "approve"
      ? `Скор ${sc.score}, DTI ${sc.dti}% — эрсдэл бага тул батлахыг санал болгож байна.`
      : sc.recommendation === "reject"
        ? `Скор ${sc.score}, DTI ${sc.dti}% — эрсдэл өндөр тул татгалзахыг санал болгож байна.`
        : `Скор ${sc.score}, DTI ${sc.dti}% — нэмэлт баримт (орлогын тодорхойлолт) авахыг санал болгож байна.`;
  return {
    application_id: a.id,
    recommendation: sc.recommendation,
    score: sc.score,
    risk_level: sc.riskLevel,
    dti: sc.dti,
    factors: sc.factors,
    summary,
    generated_at: generatedAt,
  };
}

const at = (day: string, days: number, time: string) => {
  const d = new Date(`${day}T${time}:00+08:00`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString();
};

/** Decided fixtures come with the evaluation and decision they were made with. */
function seed(): Map<number, CaseAssessment> {
  const store = new Map<number, CaseAssessment>();
  for (const a of APPLICATIONS) {
    if (a.status !== "approved" && a.status !== "rejected") continue;
    const decision: Decision = a.status === "approved" ? "approve" : "reject";
    store.set(a.id, {
      ...mockAssessment(a, at(a.submittedAt, 1, "10:15")),
      decision: { decision, at: at(a.submittedAt, 2, "11:40") },
    });
  }
  return store;
}

// On globalThis so every route bundle (chat, assessment) shares one store in dev.
const g = globalThis as { __mockAssessments?: Map<number, CaseAssessment> };
const store = (g.__mockAssessments ??= seed());

export const getAssessment = (id: number) => store.get(id) ?? null;

/** A new evaluation replaces the previous one (and any decision made on it). */
export function saveAssessment(assessment: CaseAssessment) {
  store.set(assessment.application_id, assessment);
}

/** Attaches the officer's decision; null when the case was never evaluated. */
export function recordDecision(id: number, decision: Decision, comment?: string): CaseAssessment | null {
  const current = store.get(id);
  if (!current) return null;
  const next = { ...current, decision: { decision, comment: comment || undefined, at: new Date().toISOString() } };
  store.set(id, next);
  return next;
}
