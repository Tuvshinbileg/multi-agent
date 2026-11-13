// Mock of the LOS rule engine's case alerts. The real backend runs the same checks server-side.
import { LOAN_TYPES, formatMNT, type SmartAlert } from "@/lib/los/domain";
import { mockScore, type MockApplication } from "./data";

export function ruleAlerts(a: MockApplication): SmartAlert[] {
  const alerts: SmartAlert[] = [];
  const { dti } = mockScore(a);

  if (a.overdueLoans > 0)
    alerts.push({
      id: `rule-overdue-${a.id}`,
      severity: "danger",
      title: `${a.overdueLoans} зээл хугацаа хэтэрсэн байна`,
      detail: "Зээлийн мэдээллийн санд (ЗМС) хугацаа хэтэрсэн зээл бүртгэлтэй.",
      evidence: [`Идэвхтэй зээл: ${a.activeLoans}`, `Хугацаа хэтэрсэн: ${a.overdueLoans}`],
      source: "rule",
      applicant_tab: "zms",
    });

  if (dti >= 40)
    alerts.push({
      id: `rule-dti-${a.id}`,
      severity: dti >= 60 ? "danger" : "warning",
      title: `Өр/орлогын харьцаа өндөр: DTI ${dti}%`,
      detail: "Босго 40%. Сарын төлбөр орлогод хэт их ногдож байна.",
      evidence: [
        `Сарын төлбөр ≈ ${formatMNT(Math.round((a.amount / a.termMonths) * 1.12))}`,
        `Сарын орлого: ${formatMNT(a.monthlyIncome)}`,
      ],
      source: "rule",
    });

  if (a.activeLoans >= 2)
    alerts.push({
      id: `rule-active-${a.id}`,
      severity: "warning",
      title: `${a.activeLoans} идэвхтэй зээлтэй`,
      detail: "Нийт өрийн ачааллыг ЗМС-ээс шалгана уу.",
      source: "rule",
      applicant_tab: "zms",
    });

  if (a.termMonths > LOAN_TYPES[a.loanType].maxTerm)
    alerts.push({
      id: `rule-term-${a.id}`,
      severity: "warning",
      title: "Хугацаа бүтээгдэхүүний дээд хязгаараас хэтэрсэн",
      evidence: [`Хүссэн: ${a.termMonths} сар`, `Дээд хязгаар: ${LOAN_TYPES[a.loanType].maxTerm} сар`],
      source: "rule",
    });

  const tenureDays = (Date.parse(a.submittedAt) - Date.parse(a.customerSince)) / 86_400_000;
  if (tenureDays < 365)
    alerts.push({
      id: `rule-tenure-${a.id}`,
      severity: "info",
      title: "Шинэ харилцагч (1 жилээс бага)",
      evidence: [`Харилцагч болсон: ${a.customerSince}`],
      source: "rule",
    });

  return alerts;
}
