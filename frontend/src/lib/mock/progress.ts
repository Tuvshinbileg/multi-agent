// In-memory store behind the mock GET /api/cases/{id}/progress. Replaced by Postgres later.
import { LOAN_STEP_CODES, type CaseProgress, type Decision, type LoanStep, type StepState } from "@/lib/los/domain";
import { APPLICATIONS, type MockApplication } from "./data";

type Position = { step: LoanStep; state: StepState; note?: string };

function addDays(iso: string, days: number) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Where a fixture application is in the review flow, derived from its status. */
function positionFor(a: MockApplication): Position {
  switch (a.status) {
    case "new":
      return { step: "data_fetch", state: "active" };
    case "in_review":
      return a.overdueLoans > 0
        ? { step: "analysis", state: "waiting", note: "ЗМС-д хугацаа хэтэрсэн зээл илэрсэн — тайлбар хүлээж буй" }
        : { step: "analysis", state: "active" };
    case "info_requested":
      return { step: "analysis", state: "waiting", note: "Нэмэлт баримт хүлээж буй" };
    case "approved":
      return a.submittedAt >= "2026-10-01" ? { step: "contract", state: "active" } : { step: "disbursement", state: "done" };
    case "rejected":
      return { step: "decision", state: "rejected", note: "Өр/орлогын харьцаа болон хугацаа хэтрэлтээр татгалзсан" };
  }
}

/** A progress record: a date on each finished step (two days apart in the mock), the note on the current one. */
export function buildProgress(id: number, p: Position, submittedAt: string): CaseProgress {
  const current = LOAN_STEP_CODES.indexOf(p.step);
  const last = p.state === "done" ? current : current - 1;
  const events: CaseProgress["events"] = LOAN_STEP_CODES.slice(0, last + 1).map((step, i) => ({
    step,
    date: addDays(submittedAt, i * 2),
  }));
  if (p.note) events.push({ step: p.step, note: p.note });
  return { application_id: id, current_step: p.step, state: p.state, events };
}

/** Where record_decision moves a case. */
export function positionAfterDecision(decision: Decision, comment?: string): Position {
  return decision === "approve"
    ? { step: "contract", state: "active" }
    : decision === "reject"
      ? { step: "decision", state: "rejected", note: comment || undefined }
      : { step: "analysis", state: "waiting", note: "Нэмэлт мэдээлэл хүссэн" };
}

// On globalThis so every route bundle (chat, progress) shares one store in dev.
const g = globalThis as { __mockProgress?: Map<number, CaseProgress> };
const store = (g.__mockProgress ??= new Map());

/** Stored progress, else the fixture's; null for an unknown application. */
export function getProgress(id: number): CaseProgress | null {
  const stored = store.get(id);
  if (stored) return stored;
  const a = APPLICATIONS.find((x) => x.id === id);
  return a ? buildProgress(id, positionFor(a), a.submittedAt) : null;
}

export function saveProgress(progress: CaseProgress) {
  store.set(progress.application_id, progress);
}
