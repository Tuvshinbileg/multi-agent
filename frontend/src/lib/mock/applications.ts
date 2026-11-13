// Read side of the mock backend: GET /api/applications, /api/applications/{id}, /api/portfolio.
// Shapes match the FastAPI DTOs exactly (backend/src/api/schemas/application.py). The mock routes
// and, in mock mode, the server components (lib/los/server-api.ts) both call these.
import {
  LOAN_TYPE_CODES,
  STATUS_CODES,
  type ApplicationDetail,
  type ApplicationList,
  type ApplicationListItem,
  type ApplicationQuery,
  type LoanType,
  type Portfolio,
  type Status,
} from "@/lib/los/domain";
import { APPLICATIONS, PORTFOLIO, WEEK_START, type MockApplication } from "./data";

export type QueryErrors = Record<string, string>;

const quoted = (codes: readonly string[]) =>
  codes.map((c) => `'${c}'`).join(", ").replace(/, ([^,]*)$/, " or $1");

/** Parses URL search params the way FastAPI does: repeated keys for lists, 422 per field. */
export function parseApplicationQuery(params: URLSearchParams): { query: ApplicationQuery } | { errors: QueryErrors } {
  const errors: QueryErrors = {};
  const query: ApplicationQuery = {};
  const status = params.getAll("status");
  if (status.length) {
    if (status.every((s) => (STATUS_CODES as string[]).includes(s))) query.status = status as Status[];
    else errors.status = `Input should be ${quoted(STATUS_CODES)}`;
  }
  const loanType = params.getAll("loan_type");
  if (loanType.length) {
    if (loanType.every((s) => (LOAN_TYPE_CODES as string[]).includes(s))) query.loan_type = loanType as LoanType[];
    else errors.loan_type = `Input should be ${quoted(LOAN_TYPE_CODES)}`;
  }
  const q = params.get("q");
  if (q != null) {
    if (q.length > 100) errors.q = "String should have at most 100 characters";
    else query.q = q;
  }
  const week = params.get("week");
  if (week != null) {
    if (week === "current" || isIsoDate(week)) query.week = week;
    else errors.week = "Огноо YYYY-MM-DD хэлбэртэй байна.";
  }
  const int = (key: "limit" | "offset", min: number, max?: number) => {
    const raw = params.get(key);
    if (raw == null) return;
    const n = Number(raw);
    if (!/^-?\d+$/.test(raw)) errors[key] = "Input should be a valid integer, unable to parse string as an integer";
    else if (n < min) errors[key] = `Input should be greater than or equal to ${min}`;
    else if (max != null && n > max) errors[key] = `Input should be less than or equal to ${max}`;
    else query[key] = n;
  };
  int("limit", 1, 500);
  int("offset", 0);
  return Object.keys(errors).length ? { errors } : { query };
}

function isIsoDate(s: string) {
  return /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(`${s}T00:00:00Z`));
}

/** Monday..Sunday (YYYY-MM-DD) of the week containing `week`. The mock's "current" week is the demo week. */
function weekRange(week: string): [string, string] {
  const day = new Date(`${week === "current" ? WEEK_START : week}T00:00:00Z`);
  const monday = new Date(day);
  monday.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7));
  const sunday = new Date(monday);
  sunday.setUTCDate(monday.getUTCDate() + 6);
  return [monday.toISOString().slice(0, 10), sunday.toISOString().slice(0, 10)];
}

function toListItem(a: MockApplication): ApplicationListItem {
  return {
    id: a.id,
    loan_type: a.loanType,
    amount: a.amount,
    term_months: a.termMonths,
    status: a.status,
    submitted_at: a.submittedAt,
    applicant: a.applicant,
  };
}

/** GET /api/applications: filters, newest first (submitted_at, then id), total over every match. */
export function searchApplications(query: ApplicationQuery = {}): ApplicationList {
  const { status, loan_type, q, week, limit = 100, offset = 0 } = query;
  const range = week ? weekRange(week) : null;
  const text = q?.trim().toLowerCase() ?? "";
  const digits = text.replace(/^#/, "");
  const rows = APPLICATIONS.filter(
    (a) =>
      (!status?.length || status.includes(a.status)) &&
      (!loan_type?.length || loan_type.includes(a.loanType)) &&
      (!range || (a.submittedAt >= range[0] && a.submittedAt <= range[1])) &&
      (!text || a.applicant.toLowerCase().includes(text) || (/^\d+$/.test(digits) && a.id === Number(digits))),
  ).sort((a, b) => b.submittedAt.localeCompare(a.submittedAt) || b.id - a.id);
  return { items: rows.slice(offset, offset + limit).map(toListItem), total: rows.length };
}

/** GET /api/applications/{id}; null → 404. Only the masked register number leaves the mock. */
export function getApplicationDetail(id: number): ApplicationDetail | null {
  const a = APPLICATIONS.find((x) => x.id === id);
  if (!a) return null;
  return {
    id: a.id,
    applicant: a.applicant,
    register_masked: a.registerMasked,
    phone: a.phone,
    employment_type: a.employmentType,
    monthly_income: a.monthlyIncome,
    customer_since: a.customerSince,
    active_loans: a.activeLoans,
    overdue_loans: a.overdueLoans,
    loan_type: a.loanType,
    amount: a.amount,
    term_months: a.termMonths,
    status: a.status,
    submitted_at: a.submittedAt,
  };
}

/** GET /api/portfolio?months=N (1..24): the last N months on record, oldest first. */
export function getPortfolio(months = 6): Portfolio {
  const from = Math.max(0, PORTFOLIO.months.length - months);
  return {
    months: PORTFOLIO.months.slice(from),
    disbursed_mln: PORTFOLIO.disbursedMln.slice(from),
    counts: PORTFOLIO.counts.slice(from),
    npl_pct: PORTFOLIO.nplPct.slice(from),
  };
}

export function parseMonths(raw: string | null): { months: number } | { errors: QueryErrors } {
  if (raw == null) return { months: 6 };
  if (!/^-?\d+$/.test(raw)) return { errors: { months: "Input should be a valid integer, unable to parse string as an integer" } };
  const n = Number(raw);
  if (n < 1) return { errors: { months: "Input should be greater than or equal to 1" } };
  if (n > 24) return { errors: { months: "Input should be less than or equal to 24" } };
  return { months: n };
}
