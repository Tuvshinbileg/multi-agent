// Synthetic ЗМС / ХУР responses for the mock backend, derived from the applicant fixtures.
import { LOAN_TYPES, formatMNT, type InfoFetchResult, type InfoSource } from "@/lib/los/domain";
import { findByRegister, type MockApplication } from "./data";

const LENDERS = ["Хаан банк", "Голомт банк", "ХХБ", "Төрийн банк", "Хас банк"];
const EMPLOYERS = ["Монгол Шуудан ХК", "Говь ХК", "АПУ ХК", "Тэсо ХХК", "Юнител ХХК"];
const DISTRICTS = ["Баянзүрх", "Сүхбаатар", "Хан-Уул", "Чингэлтэй", "Баянгол"];
const MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"];

const pick = <T>(list: T[], seed: number) => list[seed % list.length];

/** Birth date and gender encoded in a Mongolian register number (YYMMDD, month +20 for 2000s). */
function decodeRegister(registerNo: string) {
  const yy = Number(registerNo.slice(2, 4));
  const mm = Number(registerNo.slice(4, 6));
  const dd = registerNo.slice(6, 8);
  const year = mm > 20 ? 2000 + yy : 1900 + yy;
  const month = String(mm > 20 ? mm - 20 : mm).padStart(2, "0");
  const male = Number(registerNo[8]) % 2 === 1;
  return { birthDate: `${year}-${month}-${dd}`, gender: male ? "Эрэгтэй" : "Эмэгтэй" };
}

function zms(a: MockApplication): Omit<InfoFetchResult, "source" | "fetched_at" | "subject"> {
  const active = Array.from({ length: a.activeLoans }, (_, i) => {
    const overdue = i < a.overdueLoans;
    const amount = Math.round((a.monthlyIncome * (4 + i * 3)) / 100_000) * 100_000;
    return [
      pick(LENDERS, a.id + i),
      LOAN_TYPES[i % 2 ? "auto" : "consumer"].label,
      formatMNT(amount),
      formatMNT(Math.round(amount * 0.55)),
      overdue ? "Хугацаа хэтэрсэн" : "Хэвийн",
      `202${4 + (i % 2)}-0${3 + i}-15`,
    ];
  });
  const closed = [[pick(LENDERS, a.id + 3), LOAN_TYPES.salary.label, formatMNT(3_000_000), "2023-02-10", "2024-02-10"]];
  const balance = active.reduce((t, r) => t + Number(r[3].replace(/\D/g, "")), 0);
  return {
    summary: [
      { label: "Идэвхтэй зээл", value: String(a.activeLoans) },
      { label: "Нийт үлдэгдэл", value: formatMNT(balance) },
      {
        label: "Хугацаа хэтэрсэн",
        value: String(a.overdueLoans),
        tone: a.overdueLoans ? "danger" : "success",
      },
      {
        label: "Зээлийн түүх",
        value: a.overdueLoans ? "Эрсдэлтэй" : "Хэвийн",
        tone: a.overdueLoans ? "warning" : "success",
      },
    ],
    sections: [
      {
        title: "Идэвхтэй зээлүүд",
        columns: ["Байгууллага", "Төрөл", "Олгосон дүн", "Үлдэгдэл", "Ангилал", "Олгосон огноо"],
        rows: active,
        empty: "Идэвхтэй зээлгүй.",
      },
      {
        title: "Хаагдсан зээлүүд",
        columns: ["Байгууллага", "Төрөл", "Олгосон дүн", "Олгосон огноо", "Хаасан огноо"],
        rows: closed,
      },
    ],
  };
}

function khur(a: MockApplication, registerNo: string): Omit<InfoFetchResult, "source" | "fetched_at" | "subject"> {
  const { birthDate, gender } = decodeRegister(registerNo);
  const pensioner = a.employmentType === "pensioner";
  const insured = a.employmentType === "salaried";
  // Some declared incomes include pay that never reaches НДШ (bonuses, side work): the income check's gap case.
  const salary = a.id % 4 === 0 ? Math.round((a.monthlyIncome * 0.8) / 10_000) * 10_000 : a.monthlyIncome;
  return {
    income: pensioner || insured ? salary : undefined,
    summary: [
      { label: "Төрсөн огноо", value: birthDate },
      { label: "Хүйс", value: gender },
      { label: "Оршин суугаа хаяг", value: `Улаанбаатар, ${pick(DISTRICTS, a.id)} дүүрэг` },
      pensioner
        ? { label: "Сарын тэтгэвэр", value: formatMNT(a.monthlyIncome) }
        : { label: "НДШ-ээр тооцсон цалин", value: insured ? formatMNT(salary) : "Мэдээлэлгүй", tone: insured ? undefined : "warning" },
    ],
    sections: [
      {
        title: pensioner ? "Тэтгэврийн олголт (сүүлийн 6 сар)" : "Нийгмийн даатгалын шимтгэл (сүүлийн 6 сар)",
        columns: pensioner ? ["Сар", "Олгогч", "Дүн"] : ["Сар", "Ажил олгогч", "Цалин", "НДШ"],
        rows:
          pensioner
            ? MONTHS.map((m) => [m, "Нийгмийн даатгалын ерөнхий газар", formatMNT(a.monthlyIncome)])
            : insured
              ? MONTHS.map((m) => [m, pick(EMPLOYERS, a.id), formatMNT(salary), formatMNT(Math.round(salary * 0.115))])
              : [],
        empty: "Сүүлийн 6 сард шимтгэл төлөгдөөгүй (хувиараа эсвэл бизнес эрхлэгч).",
      },
      {
        title: "Тээврийн хэрэгсэл",
        columns: ["Улсын дугаар", "Марк", "Үйлдвэрлэсэн он"],
        rows: a.id % 2 ? [[`${1000 + (a.id % 9000)} УБ${pick(["А", "Б", "В"], a.id)}`, "Toyota Prius", "2015"]] : [],
        empty: "Бүртгэлтэй тээврийн хэрэгсэлгүй.",
      },
      {
        title: "Үл хөдлөх хөрөнгө",
        columns: ["Төрөл", "Хаяг", "Бүртгэсэн огноо"],
        rows: a.monthlyIncome >= 3_000_000 ? [["Орон сууц", `${pick(DISTRICTS, a.id + 1)} дүүрэг`, "2020-06-18"]] : [],
        empty: "Бүртгэлтэй үл хөдлөх хөрөнгөгүй.",
      },
    ],
  };
}

export function mockInfoFetch(source: InfoSource, registerNo: string): InfoFetchResult | null {
  const latest = findByRegister(registerNo)[0];
  if (!latest) return null;
  return {
    source,
    fetched_at: new Date().toISOString().slice(0, 16).replace("T", " "),
    subject: { full_name: latest.applicant, register_masked: latest.registerMasked },
    ...(source === "zms" ? zms(latest) : khur(latest, registerNo)),
  };
}
