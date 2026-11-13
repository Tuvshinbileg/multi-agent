import type { SubmitResult } from "./actions";
import type {
  Advice,
  AdviceRequest,
  AlertResolution,
  ApplicantLookup,
  ApplicationDetail,
  ApplicationInput,
  ApplicationList,
  ApplicationQuery,
  Bank,
  CaseApplicant,
  CaseAssessment,
  CaseProgress,
  DocFocus,
  InfoFetchResult,
  InfoSource,
  Portfolio,
  SmartAlert,
  StatementAnalysis,
  TrackedAlert,
} from "./domain";

// Without NEXT_PUBLIC_API_BASE_URL the UI talks to the built-in mock routes (src/app/api/mock).
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "");
export const USE_MOCK = !API_BASE;

const endpoints = {
  chat: USE_MOCK ? "/api/mock/chat" : `${API_BASE}/api/chat`,
  applications: USE_MOCK ? "/api/mock/applications" : `${API_BASE}/api/applications`,
  application: (id: number) => (USE_MOCK ? `/api/mock/applications/${id}` : `${API_BASE}/api/applications/${id}`),
  portfolio: USE_MOCK ? "/api/mock/portfolio" : `${API_BASE}/api/portfolio`,
  lookup: USE_MOCK ? "/api/mock/applicants/lookup" : `${API_BASE}/api/applicants/lookup`,
  statements: USE_MOCK ? "/api/mock/statements/analyze" : `${API_BASE}/api/statements/analyze`,
  advice: USE_MOCK ? "/api/mock/advice" : `${API_BASE}/api/advice`,
  infoFetch: USE_MOCK ? "/api/mock/info/fetch" : `${API_BASE}/api/info/fetch`,
  caseAlerts: (id: number) => (USE_MOCK ? `/api/mock/cases/${id}/alerts` : `${API_BASE}/api/cases/${id}/alerts`),
  caseAssessment: (id: number) =>
    USE_MOCK ? `/api/mock/cases/${id}/assessment` : `${API_BASE}/api/cases/${id}/assessment`,
  caseStatements: (id: number) =>
    USE_MOCK ? `/api/mock/cases/${id}/statements` : `${API_BASE}/api/cases/${id}/statements`,
  caseApplicant: (id: number) =>
    USE_MOCK ? `/api/mock/cases/${id}/applicant` : `${API_BASE}/api/cases/${id}/applicant`,
  caseInfo: (id: number) => (USE_MOCK ? `/api/mock/cases/${id}/info` : `${API_BASE}/api/cases/${id}/info`),
  caseProgress: (id: number) => (USE_MOCK ? `/api/mock/cases/${id}/progress` : `${API_BASE}/api/cases/${id}/progress`),
};

export type ChatEvent =
  | { type: "text"; delta: string }
  | { type: "tool"; name: string }
  | { type: "alert"; alert: SmartAlert }
  | { type: "focus"; focus: DocFocus }
  /** The case's assessment changed: a new evaluation, or a decision recorded against it. */
  | { type: "assessment"; assessment: CaseAssessment }
  /** The case moved to another review step (e.g. after record_decision). */
  | { type: "progress"; progress: CaseProgress }
  | { type: "done" }
  | { type: "error"; message: string };

/** Reads give up after this; a hung backend would otherwise leave server components suspended forever. */
const READ_TIMEOUT_MS = 15_000;
/** Writes that may call ЗМС/ХУР, parse a PDF or ask the model. */
const WRITE_TIMEOUT_MS = 90_000;

/** fetch with a deadline. A timeout rejects like a network error, so every caller's catch handles it. */
function timedFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const ms = init.method && init.method !== "GET" ? WRITE_TIMEOUT_MS : READ_TIMEOUT_MS;
  return fetch(url, { ...init, signal: init.signal ?? AbortSignal.timeout(ms) });
}

/** POST a chat turn and yield SSE events as they arrive. */
export async function* streamChat(
  body: { thread_id: string; message: string },
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const res = await fetch(endpoints.chat, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    yield { type: "error", message: `Сервер хариу өгсөнгүй (${res.status}).` };
    return;
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let sep;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const chunk = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      for (const line of chunk.split("\n")) {
        if (line.startsWith("data: ")) yield JSON.parse(line.slice(6)) as ChatEvent;
      }
    }
  }
}

/** Sends form values straight to the LOS API. The model never sees them. */
export async function submitApplication(values: ApplicationInput): Promise<SubmitResult> {
  try {
    const res = await timedFetch(endpoints.applications, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    const data = await res.json().catch(() => ({}));
    if (res.status === 201) return { ok: true, application: data };
    if (res.status === 422 && data.errors) return { ok: false, errors: data.errors };
    return { ok: false, errors: { _form: `Хадгалах үед алдаа гарлаа (${res.status}).` } };
  } catch {
    return { ok: false, errors: { _form: "Сервертэй холбогдож чадсангүй." } };
  }
}

export type LookupResult =
  | { ok: true; data: ApplicantLookup }
  | { ok: false; notFound?: boolean; error: string };

/**
 * Looks up an applicant and their loan applications by register number.
 * POST (not GET) so the register number stays out of URLs and access logs; the model never sees it.
 */
export async function lookupByRegister(register_no: string): Promise<LookupResult> {
  try {
    const res = await timedFetch(endpoints.lookup, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ register_no }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data };
    if (res.status === 404) return { ok: false, notFound: true, error: "Энэ регистрээр харилцагч олдсонгүй." };
    if (res.status === 422 && data.errors?.register_no) return { ok: false, error: data.errors.register_no };
    return { ok: false, error: `Хайлт хийх үед алдаа гарлаа (${res.status}).` };
  } catch {
    return { ok: false, error: "Сервертэй холбогдож чадсангүй." };
  }
}

export type InfoFetchResponse =
  | { ok: true; data: InfoFetchResult }
  | { ok: false; notFound?: boolean; error: string };

/**
 * Pulls a person's data from an external source (ЗМС, ХУР, ...) by register number.
 * Like lookupByRegister, the register number and the result go to the UI only, never to the model.
 */
export async function fetchInfo(
  source: InfoSource,
  register_no: string,
  /** The open case: the API saves the result on it when the register is its applicant's. */
  application_id?: number,
): Promise<InfoFetchResponse> {
  try {
    const res = await timedFetch(endpoints.infoFetch, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source, register_no, application_id }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data };
    if (res.status === 404) return { ok: false, notFound: true, error: "Энэ регистрээр мэдээлэл олдсонгүй." };
    if (res.status === 422 && data.errors) {
      return { ok: false, error: data.errors.register_no ?? data.errors.source ?? "Буруу утга." };
    }
    return { ok: false, error: `Мэдээлэл татах үед алдаа гарлаа (${res.status}).` };
  } catch {
    return { ok: false, error: "Сервертэй холбогдож чадсангүй." };
  }
}

export type StatementResponse = { ok: true; data: StatementAnalysis } | { ok: false; error: string };

/** Uploads a bank statement PDF for analysis. The file goes to the LOS API only; the model sees at most the aggregates. */
export async function analyzeStatement(input: {
  bank: Bank;
  file: File;
  application_id?: number;
}): Promise<StatementResponse> {
  const form = new FormData();
  form.set("bank", input.bank);
  form.set("file", input.file);
  if (input.application_id != null) form.set("application_id", String(input.application_id));
  try {
    const res = await timedFetch(endpoints.statements, { method: "POST", body: form });
    const data = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data };
    if (res.status === 422 && data.errors) {
      return { ok: false, error: data.errors.file ?? data.errors.bank ?? "Буруу утга." };
    }
    if (res.status === 413) return { ok: false, error: "Файл хэт том байна." };
    return { ok: false, error: `Шинжилгээ хийх үед алдаа гарлаа (${res.status}).` };
  } catch {
    return { ok: false, error: "Сервертэй холбогдож чадсангүй." };
  }
}

export type AdviceResponse = { ok: true; data: Advice } | { ok: false; error: string };

/** Asks the model for advice on data the officer already fetched. Shown in the chat's side panel. */
export async function requestAdvice(body: AdviceRequest): Promise<AdviceResponse> {
  try {
    const res = await timedFetch(endpoints.advice, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data };
    return { ok: false, error: `Зөвлөгөө авах үед алдаа гарлаа (${res.status}).` };
  } catch {
    return { ok: false, error: "Сервертэй холбогдож чадсангүй." };
  }
}

/** Every alert on a case with its resolution. An empty list on failure: the strip just shows what it has. */
export async function fetchCaseAlerts(caseId: number): Promise<TrackedAlert[]> {
  try {
    const res = await timedFetch(endpoints.caseAlerts(caseId));
    return res.ok ? ((await res.json()) as TrackedAlert[]) : [];
  } catch {
    return [];
  }
}

/** The case's latest AI assessment; null when there is none yet (404) or the request failed. */
export async function fetchCaseAssessment(caseId: number): Promise<CaseAssessment | null> {
  try {
    const res = await timedFetch(endpoints.caseAssessment(caseId));
    return res.ok ? ((await res.json()) as CaseAssessment) : null;
  } catch {
    return null;
  }
}

/** Where the case is in the review flow; null when unknown (404) or the request failed. */
export async function fetchCaseProgress(caseId: number): Promise<CaseProgress | null> {
  try {
    const res = await timedFetch(endpoints.caseProgress(caseId));
    return res.ok ? ((await res.json()) as CaseProgress) : null;
  } catch {
    return null;
  }
}

/** Statements analysed for the case, newest first. Null on failure (the viewer keeps what it has). */
export async function fetchCaseStatements(caseId: number): Promise<StatementAnalysis[] | null> {
  try {
    const res = await timedFetch(endpoints.caseStatements(caseId));
    return res.ok ? ((await res.json()) as StatementAnalysis[]) : null;
  } catch {
    return null;
  }
}

/** The borrower's other applications and the external data saved on the case; null on failure. */
export async function fetchCaseApplicant(caseId: number): Promise<CaseApplicant | null> {
  try {
    const res = await timedFetch(endpoints.caseApplicant(caseId));
    return res.ok ? ((await res.json()) as CaseApplicant) : null;
  } catch {
    return null;
  }
}

/** Pulls ЗМС / ХУР for the case's applicant and saves it on the case. No register number leaves the server. */
export async function fetchCaseInfo(caseId: number, source: InfoSource): Promise<InfoFetchResponse> {
  try {
    const res = await timedFetch(endpoints.caseInfo(caseId), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source }),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) return { ok: true, data };
    if (res.status === 404) return { ok: false, notFound: true, error: "Энэ зээлдэгчийн мэдээлэл олдсонгүй." };
    return { ok: false, error: `Мэдээлэл татах үед алдаа гарлаа (${res.status}).` };
  } catch {
    return { ok: false, error: "Сервертэй холбогдож чадсангүй." };
  }
}

/** Records the officer's resolution of an alert (audit trail). */
export async function resolveAlert(caseId: number, alert: SmartAlert, resolution: AlertResolution): Promise<boolean> {
  try {
    const res = await timedFetch(endpoints.caseAlerts(caseId), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ alert_id: alert.id, source: alert.source, title: alert.title, ...resolution }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

/** A read the page can't do without failed (network, 5xx, 422). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function getJson<T>(url: string): Promise<T> {
  let res: Response;
  try {
    res = await timedFetch(url, { cache: "no-store" });
  } catch (e) {
    const timedOut = e instanceof DOMException && e.name === "TimeoutError";
    throw new ApiError(0, timedOut ? "Сервер хугацаандаа хариу өгсөнгүй." : "Сервертэй холбогдож чадсангүй.");
  }
  if (!res.ok) throw new ApiError(res.status, `Өгөгдөл татах үед алдаа гарлаа (${res.status}).`);
  return (await res.json()) as T;
}

function applicationSearch(query: ApplicationQuery): string {
  const params = new URLSearchParams();
  for (const s of query.status ?? []) params.append("status", s);
  for (const t of query.loan_type ?? []) params.append("loan_type", t);
  if (query.q) params.set("q", query.q);
  if (query.week) params.set("week", query.week);
  if (query.limit != null) params.set("limit", String(query.limit));
  if (query.offset != null) params.set("offset", String(query.offset));
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

/**
 * Applications, newest first, with the total over every match. Throws ApiError on failure.
 * Server components in mock mode go through lib/los/server-api.ts (no origin to fetch a relative URL from).
 */
export function listApplications(query: ApplicationQuery = {}): Promise<ApplicationList> {
  return getJson(endpoints.applications + applicationSearch(query));
}

/** One application (register masked); null when it doesn't exist (404). Throws ApiError on other failures. */
export async function getApplication(id: number): Promise<ApplicationDetail | null> {
  try {
    return await getJson<ApplicationDetail>(endpoints.application(id));
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

/** Monthly disbursement, counts and NPL, oldest month first. Throws ApiError on failure. */
export function getPortfolio(months = 6): Promise<Portfolio> {
  return getJson(`${endpoints.portfolio}?months=${months}`);
}
