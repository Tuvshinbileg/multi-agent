// Mock of FastAPI's POST /api/statements/analyze (multipart: bank, file, application_id?).
// With an application_id of a known case the result is also saved on it (GET /api/cases/{id}/statements).
// 200 → StatementAnalysis, 422 → { errors: { bank | file } }.
// The real backend parses the PDF per bank format; the mock only checks it is a PDF and makes up aggregates and lines.
import { BANKS, STATEMENT_MAX_MB, type Bank, type StatementAnalysis } from "@/lib/los/domain";
import { saveStatement } from "@/lib/mock/case-records";
import { APPLICATIONS } from "@/lib/mock/data";
import { mockTransactions } from "@/lib/mock/transactions";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"];

export async function POST(req: Request) {
  const form = await req.formData();
  const bank = String(form.get("bank") ?? "");
  const file = form.get("file");
  if (!(bank in BANKS)) return Response.json({ errors: { bank: "Банкаа сонгоно уу." } }, { status: 422 });
  if (!(file instanceof File) || file.size === 0) {
    return Response.json({ errors: { file: "Дансны хуулгын PDF файлаа оруулна уу." } }, { status: 422 });
  }
  if (file.size > STATEMENT_MAX_MB * 1024 * 1024) {
    return Response.json({ errors: { file: `Файлын хэмжээ ${STATEMENT_MAX_MB}MB-аас ихгүй байна.` } }, { status: 422 });
  }
  const head = new TextDecoder().decode(await file.slice(0, 5).arrayBuffer());
  if (head !== "%PDF-") return Response.json({ errors: { file: "Зөвхөн PDF файл оруулна уу." } }, { status: 422 });

  await sleep(1500); // parsing a real statement takes a while; lets the loading state show

  // Deterministic per file so re-uploading the same PDF gives the same numbers.
  const seed = (file.size % 997) / 997;
  const salaryAmount = Math.round((1_800_000 + seed * 3_000_000) / 10_000) * 10_000;
  const hasSalary = seed > 0.15;
  const loanPayments = Math.round((seed * 900_000) / 10_000) * 10_000;
  const monthly = MONTHS.map((month, i) => {
    const inflow = Math.round((salaryAmount * (1.1 + ((i * 7) % 5) / 20)) / 1000) * 1000;
    const outflow = Math.round((inflow * (0.78 + seed * 0.25 + ((i * 3) % 4) / 50)) / 1000) * 1000;
    return { month, inflow, outflow };
  });
  const avg = (k: "inflow" | "outflow") => Math.round(monthly.reduce((t, m) => t + m[k], 0) / monthly.length);
  const avgInflow = avg("inflow");
  const avgOutflow = avg("outflow");
  const ratio = avgOutflow / avgInflow;

  const lines = mockTransactions({
    seed,
    salary: hasSalary ? { employer: "Монгол Шуудан ХК", amount: salaryAmount } : null,
    loanPayments,
    avgOutflow,
    gambling: seed > 0.85,
    cashBurst: seed > 0.3,
  });

  const flags: StatementAnalysis["flags"] = [
    hasSalary
      ? { label: "Тогтмол цалингийн орлоготой", tone: "success", transaction_ids: lines.salaryIds }
      : { label: "Тогтмол цалингийн орлого илрээгүй", tone: "warning" },
    ratio > 0.95
      ? { label: "Зарлага орлоготой бараг тэнцүү", tone: "danger" }
      : { label: `Орлогын ${Math.round((1 - ratio) * 100)}% хуримтлагддаг`, tone: "success" },
  ];
  if (loanPayments > 500_000)
    flags.push({ label: "Бусад байгууллагад өндөр зээлийн төлөлт", tone: "warning", transaction_ids: lines.loanIds });
  if (lines.gamblingIds.length)
    flags.push({ label: "Мөрийтэй тоглоомын гүйлгээ илэрсэн", tone: "danger", transaction_ids: lines.gamblingIds });
  if (lines.cashBurstIds.length)
    flags.push({
      label: `Сүүлийн 3 хоногт ${lines.cashBurstIds.length} удаа бэлэн мөнгө таталт хийсэн`,
      tone: "warning",
      transaction_ids: lines.cashBurstIds,
    });

  // Weekly end balance: rises on salary weeks, drains through the month.
  const start = Date.UTC(2026, 4, 3);
  const balance_trend = Array.from({ length: 26 }, (_, w) => {
    const date = new Date(start + w * 7 * 86_400_000).toISOString().slice(0, 10);
    const cycle = [1.0, 0.72, 0.48, 0.3][w % 4];
    const drift = 1 + (w / 26) * (0.35 - ratio * 0.4);
    return { date, balance: Math.round((avgInflow - avgOutflow) * 2.4 * drift * cycle + avgInflow * 0.35 * cycle) };
  });

  const shares: [string, number][] = [
    ["Хоол хүнс, дэлгүүр", 0.27],
    ["Шилжүүлэг", 0.19],
    ["Зээлийн төлөлт", loanPayments / avgOutflow],
    ["Төлбөр тооцоо (СӨХ, цахилгаан, утас)", 0.11],
    ["Бэлэн мөнгө", 0.09],
    ["Шатахуун, тээвэр", 0.07],
    ["Ресторан, кафе", 0.05],
  ];
  if (seed > 0.85) shares.push(["Мөрийтэй тоглоом", 0.04]);
  const known = shares.reduce((t, [, v]) => t + v, 0);
  shares.push(["Бусад", Math.max(0.02, 1 - known)]);
  const scale = 1 / Math.max(1, known + 0.02);
  const outflow_by_category = shares
    .map(([category, v]) => ({ category, amount: Math.round((avgOutflow * v * scale) / 1000) * 1000 }))
    .filter((c) => c.amount > 0)
    // Largest first; the "Бусад" catch-all always last.
    .sort((a, b) => Number(a.category === "Бусад") - Number(b.category === "Бусад") || b.amount - a.amount);

  const salaryIn = hasSalary ? salaryAmount : 0;
  const rest = Math.max(0, avgInflow - salaryIn);
  const inflow_by_source = [
    { source: "Цалин", amount: salaryIn },
    { source: "Хүлээн авсан шилжүүлэг", amount: Math.round((rest * 0.7) / 1000) * 1000 },
    { source: "Бусад орлого", amount: Math.round((rest * 0.3) / 1000) * 1000 },
  ].filter((s) => s.amount > 0);

  const body: StatementAnalysis = {
    id: crypto.randomUUID(),
    bank: bank as Bank,
    file_name: file.name,
    period_from: "2026-05-01",
    period_to: "2026-10-31",
    avg_inflow: avgInflow,
    avg_outflow: avgOutflow,
    avg_balance: Math.round((avgInflow - avgOutflow) * 2.4),
    salary: hasSalary ? { employer: "Монгол Шуудан ХК", amount: salaryAmount } : null,
    loan_payments: loanPayments,
    transaction_count: lines.transactions.length,
    monthly,
    balance_trend,
    outflow_by_category,
    inflow_by_source,
    flags,
    transactions: lines.transactions,
  };
  const applicationId = Number(form.get("application_id"));
  if (APPLICATIONS.some((a) => a.id === applicationId)) {
    body.application_id = applicationId;
    saveStatement(applicationId, body);
  }
  return Response.json(body);
}
