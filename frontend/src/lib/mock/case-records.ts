// In-memory per-case records for the mock backend: saved statements, alerts the agent raised and the
// officer's alert resolutions. Replaced by Postgres later.
import {
  INFO_SOURCE_CODES,
  statementAlerts,
  type AlertResolution,
  type CaseAssessment,
  type SmartAlert,
  type StatementAnalysis,
  type TrackedAlert,
} from "@/lib/los/domain";
import { ruleAlerts } from "./alerts";
import { getCaseInfo } from "./case-info";
import { APPLICATIONS } from "./data";

interface CaseRecords {
  /** Newest first. */
  statements: StatementAnalysis[];
  agentAlerts: SmartAlert[];
  resolutions: Record<string, AlertResolution>;
}

// On globalThis so every route bundle (chat, statements, alerts) shares one store in dev.
const g = globalThis as { __mockCaseRecords?: Map<number, CaseRecords> };
const store = (g.__mockCaseRecords ??= new Map());

function records(id: number): CaseRecords {
  let r = store.get(id);
  if (!r) store.set(id, (r = { statements: [], agentAlerts: [], resolutions: {} }));
  return r;
}

export const getStatements = (id: number): StatementAnalysis[] => store.get(id)?.statements ?? [];

export function saveStatement(id: number, analysis: StatementAnalysis) {
  const r = records(id);
  r.statements = [analysis, ...r.statements.filter((d) => d.id !== analysis.id)];
}

/** Alerts the agent raised in chat about this case; the same id raised twice is kept once. */
export function saveAgentAlerts(id: number, alerts: SmartAlert[]) {
  const r = records(id);
  const known = new Set(r.agentAlerts.map((a) => a.id));
  r.agentAlerts.push(...alerts.filter((a) => !known.has(a.id)));
}

export function saveResolution(id: number, alertId: string, resolution: AlertResolution) {
  records(id).resolutions[alertId] = resolution;
}

/** Everything on the case: rule engine, statement flags and agent alerts, with resolutions. */
export function caseAlerts(id: number): TrackedAlert[] {
  const app = APPLICATIONS.find((a) => a.id === id);
  const r = store.get(id);
  const all = [
    ...(app ? ruleAlerts(app) : []),
    ...(r?.statements.flatMap(statementAlerts) ?? []),
    ...(r?.agentAlerts ?? []),
  ];
  return all.map((a) => (r?.resolutions[a.id] ? { ...a, resolution: r.resolutions[a.id] } : a));
}

/** What an evaluation saved now is based on, so the case page can tell when it goes out of date. */
export function assessmentBasis(id: number): Pick<CaseAssessment, "statement_ids" | "alert_ids" | "info_fetched"> {
  const info = getCaseInfo(id);
  return {
    statement_ids: getStatements(id).map((d) => d.id),
    alert_ids: caseAlerts(id).map((a) => a.id),
    info_fetched: Object.fromEntries(
      INFO_SOURCE_CODES.flatMap((src) => (info[src] ? [[src, info[src].fetched_at]] : [])),
    ),
  };
}
