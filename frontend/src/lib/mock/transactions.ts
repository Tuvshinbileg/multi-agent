// Synthetic statement lines for the mock analyzer. The real backend returns the parsed PDF lines.
import type { StatementTransaction } from "@/lib/los/domain";

const MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"];
const round = (n: number) => Math.round(n / 1000) * 1000;

export interface MockStatementLines {
  transactions: StatementTransaction[];
  salaryIds: string[];
  loanIds: string[];
  gamblingIds: string[];
  /** Cash withdrawals in the statement's last 3 days; empty unless the burst was generated. */
  cashBurstIds: string[];
}

export function mockTransactions(opts: {
  seed: number;
  salary: { employer: string; amount: number } | null;
  loanPayments: number;
  avgOutflow: number;
  gambling: boolean;
  cashBurst: boolean;
}): MockStatementLines {
  const { seed, salary, loanPayments, avgOutflow, gambling, cashBurst } = opts;
  const rows: Omit<StatementTransaction, "id" | "balance">[] = [];
  const add = (date: string, description: string, category: string, amount: number) =>
    rows.push({ date, description, category, amount: round(amount) });

  MONTHS.forEach((m, i) => {
    const wobble = 1 + (((i * 7) % 5) - 2) / 20;
    if (salary) add(`${m}-25`, `Цалин · ${salary.employer}`, "Цалин", salary.amount);
    add(`${m}-12`, "Шилжүүлэг хүлээн авсан", "Хүлээн авсан шилжүүлэг", (salary?.amount ?? 1_500_000) * 0.25 * wobble);
    if (loanPayments > 0) add(`${m}-05`, "Зээлийн төлөлт · Хаан банк", "Зээлийн төлөлт", -loanPayments);
    add(`${m}-03`, "СӨХ, цахилгаан, интернэт", "Төлбөр тооцоо (СӨХ, цахилгаан, утас)", -avgOutflow * 0.11);
    add(`${m}-08`, "Номин супермаркет", "Хоол хүнс, дэлгүүр", -avgOutflow * 0.12 * wobble);
    add(`${m}-19`, "Эмарт", "Хоол хүнс, дэлгүүр", -avgOutflow * 0.15);
    add(`${m}-14`, "ATM бэлэн мөнгө", "Бэлэн мөнгө", -avgOutflow * 0.05);
    add(`${m}-27`, "ATM бэлэн мөнгө", "Бэлэн мөнгө", -avgOutflow * 0.04);
    add(`${m}-10`, "Шатахуун · Магнай трейд", "Шатахуун, тээвэр", -avgOutflow * 0.07);
    add(`${m}-16`, "Шилжүүлэг илгээсэн", "Шилжүүлэг", -avgOutflow * 0.19 * wobble);
    add(`${m}-21`, "Ресторан", "Ресторан, кафе", -avgOutflow * 0.05);
    if (gambling && i >= 4) add(`${m}-${i === 4 ? "18" : "22"}`, "Онлайн бооцоот тоглоом", "Мөрийтэй тоглоом", -avgOutflow * 0.04);
  });
  if (cashBurst)
    ["2026-10-29", "2026-10-29", "2026-10-30", "2026-10-31", "2026-10-31"].forEach((d, i) =>
      add(d, "ATM бэлэн мөнгө", "Бэлэн мөнгө", -(300_000 + ((seed * 1000 + i * 137) % 5) * 100_000)),
    );

  rows.sort((a, b) => a.date.localeCompare(b.date));
  let balance = round((salary?.amount ?? 1_500_000) * 0.8);
  const transactions = rows.map((r, i) => {
    balance += r.amount;
    return { ...r, id: `t${i + 1}`, balance };
  });

  const ids = (pred: (t: StatementTransaction) => boolean) => transactions.filter(pred).map((t) => t.id);
  return {
    transactions,
    salaryIds: ids((t) => t.category === "Цалин"),
    loanIds: ids((t) => t.category === "Зээлийн төлөлт"),
    gamblingIds: ids((t) => t.category === "Мөрийтэй тоглоом"),
    cashBurstIds: ids((t) => t.category === "Бэлэн мөнгө" && t.date >= "2026-10-29"),
  };
}
