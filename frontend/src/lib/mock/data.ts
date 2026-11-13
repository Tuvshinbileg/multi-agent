// Synthetic fixtures for the mock backend. Replaced by FastAPI + Postgres later.
import { DTI_LIMIT, SCORE_BANDS, type EmploymentType, type LoanType, type Status } from "@/lib/los/domain";

export interface MockApplication {
  id: number;
  applicant: string;
  /** Full synthetic register number. Only the mock lookup route reads it; it is never sent to the model. */
  registerNo: string;
  registerMasked: string;
  phone: string;
  employmentType: EmploymentType;
  monthlyIncome: number;
  customerSince: string;
  activeLoans: number;
  overdueLoans: number;
  loanType: LoanType;
  amount: number;
  termMonths: number;
  status: Status;
  submittedAt: string;
}

export const APPLICATIONS: MockApplication[] = [
  { id: 1023, applicant: "Ганбаатар Бат-Эрдэнэ", registerNo: "УБ95031412", registerMasked: "УБ****12", phone: "9911****", employmentType: "salaried", monthlyIncome: 2_800_000, customerSince: "2021-04-12", activeLoans: 1, overdueLoans: 0, loanType: "consumer", amount: 8_000_000, termMonths: 24, status: "new", submittedAt: "2026-10-21" },
  { id: 1031, applicant: "Должинсүрэн Сарантуяа", registerNo: "ЧД88072147", registerMasked: "ЧД****47", phone: "8805****", employmentType: "business_owner", monthlyIncome: 6_500_000, customerSince: "2019-08-03", activeLoans: 2, overdueLoans: 0, loanType: "business", amount: 45_000_000, termMonths: 36, status: "in_review", submittedAt: "2026-10-20" },
  { id: 1036, applicant: "Энхтайван Тэмүүлэн", registerNo: "БЗ01110508", registerMasked: "БЗ****08", phone: "9504****", employmentType: "salaried", monthlyIncome: 1_900_000, customerSince: "2023-01-17", activeLoans: 0, overdueLoans: 0, loanType: "salary", amount: 3_500_000, termMonths: 12, status: "new", submittedAt: "2026-10-22" },
  { id: 1040, applicant: "Батсүх Номин", registerNo: "СХ93042863", registerMasked: "СХ****63", phone: "9918****", employmentType: "self_employed", monthlyIncome: 2_200_000, customerSince: "2022-06-29", activeLoans: 1, overdueLoans: 1, loanType: "auto", amount: 32_000_000, termMonths: 48, status: "in_review", submittedAt: "2026-10-22" },
  { id: 1044, applicant: "Мөнхбат Хулан", registerNo: "УЕ90120991", registerMasked: "УЕ****91", phone: "8611****", employmentType: "salaried", monthlyIncome: 4_100_000, customerSince: "2020-11-05", activeLoans: 0, overdueLoans: 0, loanType: "mortgage", amount: 180_000_000, termMonths: 240, status: "new", submittedAt: "2026-10-23" },
  { id: 1047, applicant: "Цэрэндорж Ариунболд", registerNo: "ДГ61021825", registerMasked: "ДГ****25", phone: "9907****", employmentType: "pensioner", monthlyIncome: 950_000, customerSince: "2015-02-14", activeLoans: 1, overdueLoans: 0, loanType: "consumer", amount: 2_000_000, termMonths: 18, status: "new", submittedAt: "2026-10-23" },
  { id: 1018, applicant: "Оюунчимэг Гэрэлмаа", registerNo: "ХО87093074", registerMasked: "ХО****74", phone: "9433****", employmentType: "salaried", monthlyIncome: 3_300_000, customerSince: "2018-09-21", activeLoans: 1, overdueLoans: 0, loanType: "consumer", amount: 6_000_000, termMonths: 24, status: "approved", submittedAt: "2026-10-15" },
  { id: 958, applicant: "Ганбаатар Бат-Эрдэнэ", registerNo: "УБ95031412", registerMasked: "УБ****12", phone: "9911****", employmentType: "salaried", monthlyIncome: 2_400_000, customerSince: "2021-04-12", activeLoans: 1, overdueLoans: 0, loanType: "salary", amount: 4_000_000, termMonths: 12, status: "approved", submittedAt: "2025-11-03" },
  { id: 1012, applicant: "Пүрэвдорж Билгүүн", registerNo: "ӨМ99062330", registerMasked: "ӨМ****30", phone: "8890****", employmentType: "self_employed", monthlyIncome: 1_400_000, customerSince: "2024-03-02", activeLoans: 2, overdueLoans: 2, loanType: "auto", amount: 28_000_000, termMonths: 60, status: "rejected", submittedAt: "2026-10-10" },
];

/** "This week" in the demo: Monday 2026-10-19 .. Sunday 2026-10-25. */
export const WEEK_START = "2026-10-19";

export function findByRegister(registerNo: string) {
  return APPLICATIONS.filter((a) => a.registerNo === registerNo).sort((a, b) =>
    b.submittedAt.localeCompare(a.submittedAt),
  );
}

export function findApplication(id: number) {
  return APPLICATIONS.find((a) => a.id === id) ?? APPLICATIONS[0];
}

export const PORTFOLIO = {
  months: ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"],
  disbursedMln: [1240, 1385, 1510, 1420, 1655, 1180],
  counts: [86, 94, 103, 97, 112, 79],
  nplPct: [3.1, 3.0, 2.8, 2.9, 2.7, 2.6],
};

export interface MockScore {
  score: number;
  riskLevel: "low" | "medium" | "high";
  dti: number;
  factors: { label: string; impact: "positive" | "negative"; detail: string }[];
  recommendation: "approve" | "reject" | "request_info";
}

/** Same idea as the backend's rule-based scorer, simplified for the mock. */
export function mockScore(a: MockApplication): MockScore {
  const monthlyPayment = (a.amount / a.termMonths) * 1.12;
  const dti = Math.round((monthlyPayment / a.monthlyIncome) * 1000) / 10;
  let score = 650;
  const factors: MockScore["factors"] = [];
  if (dti < DTI_LIMIT) {
    score += 80;
    factors.push({ label: "Өр/орлогын харьцаа", impact: "positive", detail: `DTI ${dti}% (< ${DTI_LIMIT}%)` });
  } else {
    score -= 120;
    factors.push({ label: "Өр/орлогын харьцаа", impact: "negative", detail: `DTI ${dti}% (≥ ${DTI_LIMIT}%)` });
  }
  if (a.overdueLoans === 0) {
    score += 60;
    factors.push({ label: "Төлөлтийн түүх", impact: "positive", detail: "Хугацаа хэтрэлтгүй" });
  } else {
    score -= 90 * a.overdueLoans;
    factors.push({ label: "Төлөлтийн түүх", impact: "negative", detail: `${a.overdueLoans} зээл хугацаа хэтэрсэн` });
  }
  if (a.monthlyIncome >= 2_500_000) {
    score += 30;
    factors.push({ label: "Орлого", impact: "positive", detail: "Сарын орлого 2.5 сая₮-өөс дээш" });
  } else {
    factors.push({ label: "Орлого", impact: "negative", detail: "Сарын орлого 2.5 сая₮-өөс бага" });
  }
  score = Math.max(300, Math.min(950, score));
  const riskLevel = score >= SCORE_BANDS.low ? "low" : score >= SCORE_BANDS.medium ? "medium" : "high";
  const recommendation = riskLevel === "low" ? "approve" : riskLevel === "medium" ? "request_info" : "reject";
  return { score, riskLevel, dti, factors, recommendation };
}
