// In-memory store of the ЗМС / ХУР pulls saved on each case. Replaced by Postgres later.
import type { InfoFetchResult, InfoSource } from "@/lib/los/domain";

type CaseInfo = Partial<Record<InfoSource, InfoFetchResult>>;

// On globalThis so every route bundle (info fetch, applicant) shares one store in dev.
const g = globalThis as { __mockCaseInfo?: Map<number, CaseInfo> };
const store = (g.__mockCaseInfo ??= new Map());

export const getCaseInfo = (id: number): CaseInfo => store.get(id) ?? {};

/** The latest pull per source replaces the previous one. */
export function saveCaseInfo(id: number, result: InfoFetchResult) {
  store.set(id, { ...getCaseInfo(id), [result.source]: { ...result, application_id: id } });
}
