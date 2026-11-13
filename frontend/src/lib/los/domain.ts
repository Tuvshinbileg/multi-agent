// LOS domain constants shared by components, mock routes and prompt rules.
// The FastAPI backend mirrors these values (codes, limits) in its Pydantic schemas.

export const LOAN_TYPES = {
  consumer: { label: "Хэрэглээний", maxTerm: 36 },
  salary: { label: "Цалингийн", maxTerm: 24 },
  auto: { label: "Автомашины", maxTerm: 60 },
  business: { label: "Бизнесийн", maxTerm: 60 },
  mortgage: { label: "Орон сууцны", maxTerm: 360 },
} as const;
export type LoanType = keyof typeof LOAN_TYPES;
export const LOAN_TYPE_CODES = Object.keys(LOAN_TYPES) as [LoanType, ...LoanType[]];

export const EMPLOYMENT_TYPES = {
  salaried: "Цалинтай ажилтан",
  self_employed: "Хувиараа хөдөлмөр эрхлэгч",
  business_owner: "Бизнес эрхлэгч",
  pensioner: "Тэтгэвэр авагч",
} as const;
export type EmploymentType = keyof typeof EMPLOYMENT_TYPES;
export const EMPLOYMENT_CODES = Object.keys(EMPLOYMENT_TYPES) as [
  EmploymentType,
  ...EmploymentType[],
];

/** Credit score scale and risk bands (the backend scorer uses the same cut-offs). */
export const SCORE_MAX = 1000;
export const SCORE_BANDS = { low: 700, medium: 550 } as const; // >= low: low risk; >= medium: medium; else high
/** Debt-to-income ceiling in percent. */
export const DTI_LIMIT = 40;

/** Column labels for application lists, shared so every table uses the same terms and order. */
export const APPLICATION_COLUMNS = {
  id: "#",
  applicant: "Зээлдэгч",
  loanType: "Төрөл",
  amount: "Дүн",
  term: "Хугацаа",
  submittedAt: "Огноо",
  status: "Төлөв",
} as const;

export const STATUSES = {
  new: { label: "Шинэ", tone: "info" },
  in_review: { label: "Хянаж буй", tone: "warning" },
  approved: { label: "Батлагдсан", tone: "success" },
  rejected: { label: "Татгалзсан", tone: "danger" },
  info_requested: { label: "Нэмэлт мэдээлэл хүлээж буй", tone: "neutral" },
} as const;
export type Status = keyof typeof STATUSES;
export const STATUS_CODES = Object.keys(STATUSES) as [Status, ...Status[]];

export const DECISIONS = {
  approve: "Батлах",
  reject: "Татгалзах",
  request_info: "Нэмэлт мэдээлэл хүсэх",
} as const;
export type Decision = keyof typeof DECISIONS;

/** Mongolian civil register number: 2 Cyrillic letters + 8 digits (e.g. УБ12345678). */
export const REGISTER_RE = /^[А-ЯЁӨҮ]{2}\d{8}$/;
export const REGISTER_HINT = "Регистр 2 кирилл үсэг + 8 оронтой тоо байна (жишээ: УБ12345678).";

export const AMOUNT_MIN = 500_000;
export const AMOUNT_MAX = 1_000_000_000;
export const TERM_MIN = 3;

/** Values the LoanApplicationForm collects. Field names match the backend API. */
export interface ApplicationInput {
  last_name: string;
  first_name: string;
  register_no: string;
  phone: string;
  employment_type: EmploymentType | "";
  monthly_income: number | null;
  loan_type: LoanType | "";
  amount: number | null;
  term_months: number | null;
}

export type FieldErrors = Partial<Record<keyof ApplicationInput | "_form", string>>;

export interface CreatedApplication {
  id: number;
  loan_type: LoanType;
  amount: number;
  term_months: number;
  status: Status;
}

/** Response of POST /api/applicants/lookup. Only the masked register number comes back. */
export interface ApplicantLookup {
  applicant: {
    full_name: string;
    register_masked: string;
    phone: string;
    employment_type: EmploymentType;
    monthly_income: number;
    customer_since: string;
    active_loans: number;
    overdue_loans: number;
  };
  applications: {
    id: number;
    loan_type: LoanType;
    amount: number;
    term_months: number;
    status: Status;
    submitted_at: string;
  }[];
}

/** Stages of a loan application's review, in order. LoanProgress shows where an application is. */
export const LOAN_STEPS = {
  received: { label: "Хүсэлт хүлээн авсан", description: "Маягт бөглөж бүртгэсэн" },
  data_fetch: { label: "Мэдээлэл татах", description: "ЗМС, ХУР-аас лавлагаа авах" },
  analysis: { label: "Санхүүгийн шинжилгээ", description: "Орлого, DTI, скоринг" },
  decision: { label: "Шийдвэр", description: "Зээлийн ажилтан / хорооны шийдвэр" },
  contract: { label: "Гэрээ байгуулах", description: "Зээлийн гэрээ, барьцаа баталгаажуулах" },
  disbursement: { label: "Олголт", description: "Зээлийг дансанд шилжүүлэх" },
} as const;
export type LoanStep = keyof typeof LOAN_STEPS;
export const LOAN_STEP_CODES = Object.keys(LOAN_STEPS) as [LoanStep, ...LoanStep[]];

/**
 * State of the current step: active = in progress, waiting = blocked on more info,
 * rejected = the process stopped here, done = the current step (and so the whole flow up to it) is finished.
 */
export const STEP_STATES = ["active", "waiting", "rejected", "done"] as const;
export type StepState = (typeof STEP_STATES)[number];

/**
 * External sources the officer can pull a customer's data from by register number.
 * Add a new source here (and on the backend); the InfoFetch component lists them automatically.
 */
export const INFO_SOURCES = {
  zms: { label: "ЗМС", description: "Зээлийн мэдээллийн сан" },
  khur: { label: "ХУР", description: "Төрийн мэдээлэл солилцооны систем" },
} as const;
export type InfoSource = keyof typeof INFO_SOURCES;
export const INFO_SOURCE_CODES = Object.keys(INFO_SOURCES) as [InfoSource, ...InfoSource[]];

/**
 * Response of POST /api/info/fetch. Source-agnostic so new sources need no new UI:
 * key facts in `summary`, record lists in `sections`.
 */
export interface InfoFetchResult {
  source: InfoSource;
  fetched_at: string;
  subject: { full_name: string; register_masked: string };
  summary: { label: string; value: string; tone?: "success" | "warning" | "danger" }[];
  sections: { title: string; columns: string[]; rows: string[][]; empty?: string }[];
  /** Monthly income the source confirms (ХУР: НДШ salary or pension), for the income cross-check. */
  income?: number;
  /** Set when the result was saved on that case (the register matched its applicant). */
  application_id?: number;
}

/** Banks whose statement PDFs the analyzer can parse. Add a bank here (and on the backend) to offer it. */
export const BANKS = {
  khan: "Хаан банк",
  golomt: "Голомт банк",
  tdb: "Худалдаа хөгжлийн банк",
  state: "Төрийн банк",
  xac: "Хас банк",
  capitron: "Капитрон банк",
  bogd: "Богд банк",
} as const;
export type Bank = keyof typeof BANKS;
export const BANK_CODES = Object.keys(BANKS) as [Bank, ...Bank[]];

export const STATEMENT_MAX_MB = 10;

/** One parsed statement line. Shown to the officer in the document viewer only; never sent to the model. */
export interface StatementTransaction {
  id: string;
  date: string;
  description: string;
  category: string;
  /** Signed: credits positive, debits negative. */
  amount: number;
  balance: number;
}

/**
 * Response of POST /api/statements/analyze. The aggregates may go to the model (advice, chat summary);
 * `transactions` are for the document viewer only.
 */
export interface StatementAnalysis {
  id: string;
  bank: Bank;
  file_name: string;
  period_from: string;
  period_to: string;
  avg_inflow: number;
  avg_outflow: number;
  avg_balance: number;
  /** Regular salary credits found in the statement, if any. */
  salary: { employer: string; amount: number } | null;
  /** Monthly repayments to other lenders found in the statement. */
  loan_payments: number;
  /** Number of transactions the analysis was built from. */
  transaction_count: number;
  monthly: { month: string; inflow: number; outflow: number }[];
  /** End-of-week balance across the statement period. */
  balance_trend: { date: string; balance: number }[];
  /** Monthly average spending per category, largest first. */
  outflow_by_category: { category: string; amount: number }[];
  /** Monthly average income per source. */
  inflow_by_source: { source: string; amount: number }[];
  /** transaction_ids: the lines behind the flag, highlighted when the officer asks "Яагаад?". */
  flags: { label: string; tone: "success" | "warning" | "danger"; transaction_ids?: string[] }[];
  transactions: StatementTransaction[];
  /** Set when the statement was saved on that case (uploaded with its application_id). */
  application_id?: number;
}

/** Warning/danger flags of a statement as case alerts pointing at their lines (same ids client and server). */
export function statementAlerts(r: StatementAnalysis): SmartAlert[] {
  return r.flags.flatMap((f, i) =>
    f.tone === "success"
      ? []
      : [
          {
            id: `stmt-${r.id}-${i}`,
            severity: f.tone,
            title: f.label,
            evidence: [`${BANKS[r.bank]} · ${r.file_name}`, `Хугацаа: ${r.period_from} – ${r.period_to}`],
            source: "statement" as const,
            focus: f.transaction_ids?.length ? { label: f.label, doc: r.id, ids: f.transaction_ids } : undefined,
          },
        ],
  );
}

/** What an AI advice request is about: an external-source fetch or a statement analysis. */
export type AdviceKind = InfoSource | "statement";

/**
 * Body of POST /api/advice. `data` is the already-fetched result with the name removed and only the
 * masked register number kept; it is the only customer data the model sees for advice.
 */
export interface AdviceRequest {
  kind: AdviceKind;
  subject?: string;
  application_id?: number;
  data: unknown;
}

/** Response of POST /api/advice. */
export interface Advice {
  verdict: "positive" | "caution" | "negative";
  headline: string;
  summary: string;
  points: { label: string; detail: string; tone: "success" | "warning" | "danger" }[];
  recommendations: string[];
  generated_at: string;
}

const mnt = new Intl.NumberFormat("mn-MN", { maximumFractionDigits: 0 });

export function formatMNT(value: number | undefined): string {
  return value == null ? "…" : `${mnt.format(value)}₮`;
}

export function formatDate(iso: string | undefined): string {
  return iso ? iso.slice(0, 10) : "…";
}

/** A risk signal on a loan case, shown in the workspace alert strip until the officer resolves it. */
export type AlertSeverity = "danger" | "warning" | "info";
export const ALERT_SEVERITY_ORDER: Record<AlertSeverity, number> = { danger: 0, warning: 1, info: 2 };

export interface SmartAlert {
  /** Stable per signal (e.g. "rule-overdue-1040"), so the same signal raised twice shows once. */
  id: string;
  severity: AlertSeverity;
  title: string;
  detail?: string;
  /** Facts behind the alert, shown under "Яагаад?". */
  evidence?: string[];
  /** rule: LOS rule engine · statement: statement analysis flags · agent: raised by the AI during chat. */
  source: "rule" | "statement" | "agent";
  /** Document lines behind the alert; "Яагаад?" highlights them in the viewer. */
  focus?: DocFocus;
  /** Tab of the case's Зээлдэгч card that holds the evidence (e.g. zms for an overdue loan). */
  applicant_tab?: ApplicantTab;
}

/**
 * What to highlight in the document viewer. Filters, not raw lines, so the agent can point at
 * "all cash withdrawals" without seeing the transactions. Matches rows passing every given filter.
 */
export interface DocFocus {
  /** Shown above the highlighted rows, e.g. "Орлогын гүйлгээ". */
  label: string;
  /** Statement id; omitted → the latest statement on the case. */
  doc?: string;
  ids?: string[];
  direction?: "in" | "out";
  categories?: string[];
}

/** Whether a statement line passes every filter of a focus (shared by the viewer and DocRef counts). */
export function matchesFocus(t: StatementTransaction, f: DocFocus) {
  if (f.ids && !f.ids.includes(t.id)) return false;
  if (f.direction === "in" && t.amount <= 0) return false;
  if (f.direction === "out" && t.amount >= 0) return false;
  if (f.categories?.length && !f.categories.includes(t.category)) return false;
  return true;
}

/** The officer's call on an alert. Sent to the API as the audit record. */
export interface AlertResolution {
  action: "acknowledged" | "dismissed";
  reason: string;
  at: string;
}

/** An alert with the officer's resolution, if any (GET /api/cases/{id}/alerts returns these). */
export type TrackedAlert = SmartAlert & { resolution?: AlertResolution };

export interface ScoreFactor {
  label: string;
  impact: "positive" | "negative";
  detail?: string;
}

/**
 * The AI's latest evaluation of a case (GET /api/cases/{id}/assessment, and the {"type":"assessment"}
 * chat event after calculate_score). Pinned in the case workspace so it outlives the chat thread.
 */
export interface CaseAssessment {
  application_id: number;
  recommendation: Decision;
  score: number;
  risk_level: "low" | "medium" | "high";
  dti: number;
  factors: ScoreFactor[];
  /** One or two sentences: why this recommendation. */
  summary: string;
  generated_at: string;
  /** What the evaluation saw. Anything added since (a statement, an alert, a fresh ЗМС/ХУР pull) marks it out of date. */
  statement_ids?: string[];
  alert_ids?: string[];
  /** fetched_at of each ЗМС / ХУР pull it saw; a missing or different value means newer data. */
  info_fetched?: Partial<Record<InfoSource, string>>;
  /** The officer's recorded decision, once made (shown against the AI's recommendation). */
  decision?: { decision: Decision; comment?: string; at: string };
}

/**
 * Where a case is in the review flow (GET /api/cases/{id}/progress, and the {"type":"progress"} chat
 * event when a step changes). Same shape as LoanProgress's props.
 */
export interface CaseProgress {
  application_id: number;
  current_step: LoanStep;
  state: StepState;
  /** Dates for finished steps; a note on the current one says what it is waiting for. */
  events: { step: LoanStep; date?: string; note?: string }[];
}

/** Tabs of the case's Зээлдэгч card; the active one is kept in the URL (?tab=). */
export const APPLICANT_TABS = {
  profile: "Ерөнхий",
  history: "Зээлийн түүх",
  zms: "ЗМС",
  khur: "ХУР",
} as const;
export type ApplicantTab = keyof typeof APPLICANT_TABS;

/**
 * Response of GET /api/cases/{id}/applicant: the borrower beyond the application form.
 * The register number stays on the server; the case id is enough to look things up.
 */
export interface CaseApplicant {
  application_id: number;
  /** The applicant's other applications, newest first (this one excluded). */
  history: ApplicantLookup["applications"];
  /** External-source pulls saved on this case. */
  info: Partial<Record<InfoSource, InfoFetchResult>>;
}

/** One row of an application list (lookup, history, GET /api/applications). */
export type ApplicationRow = ApplicantLookup["applications"][number];

/** Row of GET /api/applications: newest first (submitted_at, then id). */
export interface ApplicationListItem extends ApplicationRow {
  applicant: string;
}

/** Response of GET /api/applications. total counts every match, not just this page. */
export interface ApplicationList {
  items: ApplicationListItem[];
  total: number;
}

/** Query of GET /api/applications. Arrays repeat the param (?status=new&status=in_review). */
export interface ApplicationQuery {
  status?: Status[];
  loan_type?: LoanType[];
  /** Applicant name (substring) or "#id". */
  q?: string;
  /** "current" or any YYYY-MM-DD: applications submitted that Monday..Sunday. */
  week?: string;
  /** 1..500, default 100. */
  limit?: number;
  offset?: number;
}

/** Response of GET /api/applications/{id}. Register and phone come masked; the full register never leaves the server. */
export interface ApplicationDetail {
  id: number;
  applicant: string;
  register_masked: string;
  phone: string;
  employment_type: EmploymentType;
  monthly_income: number;
  customer_since: string;
  active_loans: number;
  overdue_loans: number;
  loan_type: LoanType;
  amount: number;
  term_months: number;
  status: Status;
  submitted_at: string;
}

/** Response of GET /api/portfolio?months=6: per month, oldest first; all arrays the same length. */
export interface Portfolio {
  months: string[];
  disbursed_mln: number[];
  counts: number[];
  npl_pct: number[];
}
