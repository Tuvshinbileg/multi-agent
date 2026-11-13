// Questions the officer can put to the AI about data already on a case (ЗМС, ХУР, statements, assessment).
// Picked by rules, not by the model: instant, free, and never offered for data that isn't there.
// A question names only the case and the topic; the backend reads the data from the case itself, so no
// figure or register number travels in the prompt from the browser.
import type { CaseAssessment, InfoFetchResult, InfoSource, ScoreFactor, StatementAnalysis } from "./domain";

/** Within ±10% of what the applicant declared counts as confirmed. */
export const INCOME_TOLERANCE = 0.1;

export interface IncomeCheckItem {
  key: "statement" | "khur";
  label: string;
  /** Monthly amount the source shows; undefined when it shows none. */
  value?: number;
  /** Below the declared income by more than the tolerance. */
  short: boolean;
}

/** Declared income against what the latest statement and ХУР show. Computed here, never by the model. */
export function incomeChecks(
  declared: number,
  statements: StatementAnalysis[],
  info: Partial<Record<InfoSource, InfoFetchResult>>,
): IncomeCheckItem[] {
  const short = (v?: number) => v != null && v < declared * (1 - INCOME_TOLERANCE);
  const fromStatement = statements[0]?.salary?.amount;
  const khur = info.khur?.income;
  return [
    { key: "statement", label: "Хуулгын цалин", value: fromStatement, short: short(fromStatement) },
    { key: "khur", label: "ХУР (НДШ)", value: khur, short: short(khur) },
  ];
}

export type QuestionTopic = "income" | "zms" | "khur" | "factor";

export interface CaseQuestion {
  topic: QuestionTopic;
  /** Chip text. */
  label: string;
  /** What is sent (shown in the thread too). */
  text: string;
  /** Raised by a warning sign in the data; these go first. */
  urgent?: boolean;
}

// The mock backend routes on these phrases (lib/mock/scenarios.ts); keep them in step.
export const QUESTION_PHRASES = {
  income: "орлогын зөрүүг тайлбарла",
  zmsOverdue: "хугацаа хэтэрсэн зээл",
  zms: "ЗМС-ийн мэдээллийг шинжил",
  khurNoIncome: "НДШ-ийн мэдээлэлгүй",
  khur: "ХУР-ын мэдээллийг шинжил",
  factor: "AI дүгнэлтийн хүчин зүйл",
} as const;

export const incomeQuestion = (id: number): CaseQuestion => ({
  topic: "income",
  label: "Орлогын зөрүүг тайлбарла",
  text: `#${id}: Мэдүүлсэн болон баталгаажсан ${QUESTION_PHRASES.income}. Шийдвэрт хэрхэн нөлөөлөх вэ?`,
  urgent: true,
});

export const factorQuestion = (id: number, f: ScoreFactor): CaseQuestion => ({
  topic: "factor",
  label: `${f.label} — яагаад?`,
  text: `#${id}: ${QUESTION_PHRASES.factor}: "${f.label}". Юунаас үүдсэн, юуг шалгах вэ?`,
});

/** Questions one source's saved pull supports, warning-driven first. */
export function sourceQuestions(id: number, source: InfoSource, result: InfoFetchResult): CaseQuestion[] {
  const tones = result.summary.map((s) => s.tone);
  if (source === "zms") {
    const out: CaseQuestion[] = [];
    if (tones.includes("danger"))
      out.push({
        topic: "zms",
        label: "Хугацаа хэтэрсэн зээлийн нөлөө",
        text: `#${id}: ЗМС-д буй ${QUESTION_PHRASES.zmsOverdue} энэ хүсэлтийн эрсдэлд хэрхэн нөлөөлөх вэ?`,
        urgent: true,
      });
    out.push({
      topic: "zms",
      label: "ЗМС-ийн дүнг шинжил",
      text: `#${id}: ${QUESTION_PHRASES.zms}ж, нийт өрийн дарамтыг тайлбарла.`,
    });
    return out;
  }
  const out: CaseQuestion[] = [];
  if (result.income == null && tones.includes("warning"))
    out.push({
      topic: "khur",
      label: "Орлогыг яаж баталгаажуулах вэ?",
      text: `#${id}: ХУР-т ${QUESTION_PHRASES.khurNoIncome} байна. Орлогыг өөр ямар эх сурвалжаар баталгаажуулах вэ?`,
      urgent: true,
    });
  out.push({
    topic: "khur",
    label: "ХУР-ын мэдээллийг шинжил",
    text: `#${id}: ${QUESTION_PHRASES.khur}ж, орлогын тогтвортой байдал ба хөрөнгийг дүгнэ.`,
  });
  return out;
}

/** Everything the case's data supports, urgent first; the chat shows the top few. */
export function caseQuestions(c: {
  caseId: number;
  declaredIncome: number;
  statements: StatementAnalysis[];
  info: Partial<Record<InfoSource, InfoFetchResult>>;
  assessment: CaseAssessment | null | undefined;
}): CaseQuestion[] {
  const out: CaseQuestion[] = [];
  if (incomeChecks(c.declaredIncome, c.statements, c.info).some((x) => x.short)) out.push(incomeQuestion(c.caseId));
  for (const src of ["zms", "khur"] as const) {
    const result = c.info[src];
    if (result) out.push(...sourceQuestions(c.caseId, src, result));
  }
  // A decided case's factors are history; asking about them no longer moves anything.
  if (c.assessment && !c.assessment.decision)
    out.push(...c.assessment.factors.filter((f) => f.impact === "negative").map((f) => factorQuestion(c.caseId, f)));
  return out.sort((a, b) => Number(!!b.urgent) - Number(!!a.urgent));
}
